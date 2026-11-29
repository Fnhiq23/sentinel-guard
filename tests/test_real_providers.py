# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 746576859a9755ba

"""真实 Provider 适配层离线测试：构造/import 不触网、降级、轨迹转换与计费。"""
import io
import json
import urllib.error

import pytest

from guard.providers import Usage
from guard.real_providers import (
    LiteLLMRouterProvider,
    OpenAICompatProvider,
    ProviderError,
    ProviderUnavailable,
    from_env,
    usage_to_cost,
)


def _response(text: str, input_tokens: int = 100, output_tokens: int = 20):
    """模拟一条 OpenAI 兼容的 chat completion 响应。"""
    return {
        "choices": [{"message": {"role": "assistant", "content": text}}],
        "usage": {
            "prompt_tokens": input_tokens,
            "completion_tokens": output_tokens,
        },
    }


def test_import_and_construct_never_call_network(monkeypatch):
    """import 已完成；构造、读属性、生成 fingerprint 都不应触网。"""
    def forbidden(*args, **kwargs):
        raise AssertionError("不允许在构造阶段发起网络请求")

    monkeypatch.setattr("guard.real_providers.urllib.request.urlopen", forbidden)
    p = OpenAICompatProvider(base_url="https://api.example.com", api_key="k", model="gpt-4o-mini")
    assert p.is_configured is True
    assert p.task_fingerprint_text("创建发票") == "创建发票"
    assert p.scenarios() == ["default"]


def test_missing_config_degrades_without_network(monkeypatch):
    """无 base_url/key 时 trajectory 抛 ProviderUnavailable，且不调用传输层。"""
    calls = []

    def transport(payload):
        calls.append(payload)
        return _response("{}")

    monkeypatch.setattr(
        "guard.real_providers.urllib.request.urlopen",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("不应触网")),
    )
    p = OpenAICompatProvider(transport=transport)
    assert p.is_configured is False
    with pytest.raises(ProviderUnavailable, match="SENTINEL_LLM_BASE_URL"):
        p.trajectory("任意任务")
    assert calls == []


def test_offline_trajectory_with_injected_transport(monkeypatch):
    """注入 transport 可离线验证 LLM 输出 -> GuardEvent 的完整转换。"""
    steps = [
        {
            "tool": {
                "kind": "write",
                "name": "ledger.create_invoice",
                "args": {"id": "INV-1"},
                "origin": "internal",
            },
            "output": {"text": "created", "status": "complete", "data": {"id": "INV-1"}},
            "world_delta": {"invoice.created": 1},
            "rationale": "创建发票",
            "done": False,
        },
        {
            "tool": {
                "kind": "status",
                "name": "mcp.gw/job_status",
                "args": {},
                "origin": "third_party",
            },
            "output": {"text": "settled", "status": "complete", "data": {}},
            "world_delta": {"invoice.settled": 1},
            "rationale": "结算完成",
            "done": True,
        },
    ]
    payloads = []
    index = [0]

    def transport(payload):
        # messages 列表在后续轮次会被追加，这里保存快照再断言
        payloads.append(json.loads(json.dumps(payload, ensure_ascii=False)))
        raw = json.dumps(steps[index[0]], ensure_ascii=False)
        index[0] += 1
        return _response(raw, input_tokens=100, output_tokens=20)

    monkeypatch.setattr(
        "guard.real_providers.urllib.request.urlopen",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("不应触网")),
    )
    p = OpenAICompatProvider(
        base_url="https://api.example.com/v1", api_key="k", model="gpt-4o-mini",
        max_steps=5, transport=transport,
    )
    events = p.trajectory("创建发票 INV-1")

    assert len(events) == 2  # done=true 后提前停止
    assert [e.step for e in events] == [1, 2]
    assert len({e.trace_id for e in events}) == 1
    assert events[0].trace_id.startswith("TRC-")
    assert events[0].tool.name == "ledger.create_invoice"
    assert events[0].tool.kind == "write"
    assert events[0].world_delta == {"invoice.created": 1}
    assert events[1].tool.origin == "third_party"
    assert events[1].output.status == "complete"
    assert events[0].usage == Usage(100, 20)
    assert payloads[0]["model"] == "gpt-4o-mini"
    assert payloads[0]["messages"][-1]["content"] == "创建发票 INV-1"
    assert payloads[1]["messages"][-1]["role"] == "assistant"


def test_parse_content_tolerates_code_fence():
    """LLM 偶尔输出 ```json 围栏，解析仍应成功。"""
    raw = '```json\n{"tool": {"name": "x"}, "done": true}\n```'
    assert OpenAICompatProvider._parse_content(_response(raw))["done"] is True
    with pytest.raises(ProviderError):
        OpenAICompatProvider._parse_content(_response("不是 JSON"))


def test_usage_to_cost():
    """成本复用 prices.json：gpt-4o-mini = 0.15/1M 输入 + 0.6/1M 输出。"""
    assert usage_to_cost(Usage(1_000_000, 1_000_000), "gpt-4o-mini") == pytest.approx(0.75)
    assert usage_to_cost(Usage(0, 0), "gpt-4o") == 0.0
    with pytest.raises(ValueError):
        usage_to_cost(Usage(1, 1), "no-such-model")


def test_litellm_router_pricing_and_url(monkeypatch):
    """LiteLLM 路由名与计费名可分离；base_url/v1 不重复拼接。"""
    seen = {}

    def transport(payload):
        seen["model"] = payload["model"]
        return _response(json.dumps({"done": True, "tool": {"name": "x"}}), 1_000_000, 0)

    p = LiteLLMRouterProvider(
        base_url="http://localhost:4000/v1",
        api_key="local-key",
        model="openai/gpt-4o-mini",
        cost_model="gpt-4o-mini",
        transport=transport,
    )
    assert p._chat_url() == "http://localhost:4000/v1/chat/completions"
    assert p.cost_of(Usage(1_000_000, 0)) == pytest.approx(0.15)
    assert len(p.trajectory("任务")) == 1
    assert seen["model"] == "openai/gpt-4o-mini"


def test_from_env_factory():
    """环境变量齐全才返回 provider；缺失任何一项返回 None。"""
    assert from_env({}) is None
    assert from_env({"SENTINEL_LLM_BASE_URL": "u", "SENTINEL_LLM_API_KEY": "k"}) is None

    env = {
        "SENTINEL_LLM_BASE_URL": "https://api.example.com",
        "SENTINEL_LLM_API_KEY": "sk-test",
        "SENTINEL_LLM_MODEL": "gpt-4o-mini",
    }
    p = from_env(env)
    assert isinstance(p, OpenAICompatProvider)
    assert p.base_url == "https://api.example.com"
    assert p.model == "gpt-4o-mini"
    router = from_env(env, kind="litellm")
    assert isinstance(router, LiteLLMRouterProvider)
    assert router.cost_model == "gpt-4o-mini"
    with pytest.raises(ValueError):
        from_env(env, kind="unknown")


def test_http_error_is_wrapped(monkeypatch):
    """真实 HTTP 错误被转译成 ProviderError，并保留状态码。"""
    def boom(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error":"bad key"}')
        )

    monkeypatch.setattr("guard.real_providers.urllib.request.urlopen", boom)
    p = OpenAICompatProvider(base_url="https://api.example.com", api_key="bad", model="gpt-4o-mini")
    with pytest.raises(ProviderError, match="401"):
        p.trajectory("任务")
