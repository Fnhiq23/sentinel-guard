# SPDX-FileCopyrightText: 2026 Fnhiq23 <80306495@qq.com>
# SPDX-License-Identifier: MIT
# SENTINEL provenance marker: SENTINEL-CREATIVE-2026-FNHIQ23
# File-ID: 8166470904efa602

"""真实 LLM Provider 适配层：把 OpenAI 兼容端点的一次或多次调用转成 GuardEvent 序列。

设计约束：
  - 仅使用标准库 ``urllib``，不依赖 openai / litellm SDK；
  - import 模块、构造对象都不会发起网络请求，只有显式调用 :meth:`trajectory`
    （或 :meth:`_chat_completion` / :meth:`_http_post`）才会触网；
  - 未配置 base_url / api_key 时 :meth:`trajectory` 抛出 :class:`ProviderUnavailable`，
    不主动发请求，调用方可用 ``from_env() is None`` 判断并回退到 MockProvider；
  - 计费复用 :mod:`guard.prices` 的离线定价表（prices.json），不依赖付费 API。
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from .providers import COMPUTE, INTERNAL, GuardEvent, Output, Provider, ToolCall, Usage

_PRICE_PATH = Path(__file__).parent / "prices.json"

# 可注入的传输层：便于离线测试替换，签名与 _chat_completion 的 payload 对齐
Transport = Callable[[Dict[str, Any]], Dict[str, Any]]

_SYSTEM_PROMPT = (
    "你是 SENTINEL 网关监控下的 Agent。每一步只输出一个 JSON 对象，"
    "不要输出 Markdown 代码块或任何额外文字。字段：\n"
    '{"tool":{"kind":"write|status|compute","name":"工具名","args":{},'
    '"origin":"internal|third_party"},'
    '"output":{"text":"输出文本","status":"pending|complete|error","data":{}},'
    '"world_delta":{},"rationale":"本步理由","done":false}\n'
    "只有业务任务真正完成时才把 done 设为 true；第三方状态工具只有在状态确实结束时"
    "才把 output.status 置为 complete。"
)


class ProviderError(RuntimeError):
    """Provider 调用或响应解析失败。"""


class ProviderUnavailable(ProviderError):
    """未配置真实端点；调用方应回退到离线 provider，而非发起网络请求。"""


@lru_cache(maxsize=1)
def _load_prices() -> Dict[str, Dict[str, float]]:
    """惰性读取 prices.json（本地文件，不涉及网络）。"""
    with _PRICE_PATH.open("r", encoding="utf-8") as f:
        data: Dict[str, Dict[str, float]] = json.load(f)
    return data


def usage_to_cost(usage: Usage, model: str) -> float:
    """按 prices.json 的每百万 token 定价计算美元成本。

    Args:
        usage: 一次 LLM 调用的 token 用量。
        model: prices.json 中的模型名；未知模型抛出 ValueError。

    Returns:
        美元金额（float）。
    """
    prices = _load_prices()
    if model not in prices:
        raise ValueError(f"价格表中没有模型 {model}")
    price = prices[model]
    return (
        usage.input_tokens * price["input"] + usage.output_tokens * price["output"]
    ) / 1_000_000.0


class OpenAICompatProvider(Provider):
    """通过 OpenAI 兼容 ``/v1/chat/completions`` 端点产出统一轨迹。

    每次 LLM 响应被要求返回一个 JSON 步骤；循环调用直到 ``done=true`` 或
    达到 ``max_steps``。响应中的 ``usage`` 直接作为 GuardEvent.usage，因此
    网关的成本核算对应真实调用。
    """

    def __init__(
        self,
        base_url: str = "",
        api_key: str = "",
        model: str = "gpt-4o-mini",
        *,
        timeout: float = 20.0,
        max_steps: int = 12,
        transport: Optional[Transport] = None,
    ) -> None:
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key or ""
        self.model = model or ""
        self.timeout = float(timeout)
        self.max_steps = int(max_steps)
        if self.max_steps < 1:
            raise ValueError("max_steps 必须 >= 1")
        self._transport = transport  # 仅用于离线注入，默认 None = 走真实 HTTP

    # ---------------------------- 配置检查 ---------------------------- #
    @property
    def is_configured(self) -> bool:
        """是否具备发起真实调用所需的最小配置。"""
        return bool(self.base_url and self.api_key and self.model)

    def _require_configured(self) -> None:
        if not self.is_configured:
            raise ProviderUnavailable(
                "未配置真实 LLM 端点（需要 SENTINEL_LLM_BASE_URL / "
                "SENTINEL_LLM_API_KEY / SENTINEL_LLM_MODEL）；"
                "已跳过网络请求，请改用 MockProvider 或补全配置"
            )

    def _chat_url(self) -> str:
        """兼容用户填 base_url、base_url/v1 或完整端点三种写法。"""
        base = self.base_url.rstrip("/")
        if base.endswith("/v1/chat/completions"):
            return base
        if base.endswith("/v1"):
            return base + "/chat/completions"
        return base + "/v1/chat/completions"

    # ---------------------------- 网络调用 ---------------------------- #
    def _http_post(self, url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """唯一的真实网络出口；显式调用才会执行。"""
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json; charset=utf-8",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:200]
            raise ProviderError(f"LLM 端点返回 HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise ProviderError(f"无法连接 LLM 端点 {url}: {exc.reason}") from exc
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ProviderError("LLM 端点返回的不是合法 JSON") from exc
        if not isinstance(data, dict):
            raise ProviderError("LLM 端点返回的 JSON 顶层必须是对象")
        return data

    def _chat_completion(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        """显式方法：发起一次 chat completion；可注入 transport 以便离线测试。"""
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.0,
        }
        if self._transport is not None:
            return self._transport(payload)
        return self._http_post(self._chat_url(), payload)

    # ---------------------------- 响应解析 ---------------------------- #
    @staticmethod
    def _parse_content(response: Mapping[str, Any]) -> Dict[str, Any]:
        """从 chat completion 响应里解析出步骤 JSON（容忍代码块围栏）。"""
        try:
            content = response["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("LLM 响应缺少 choices[0].message.content") from exc
        if not isinstance(content, str):
            raise ProviderError("LLM 响应 content 不是字符串")
        text = content.strip()
        if text.startswith("```"):
            text = text.strip("`")
            if "\n" in text:
                text = text.split("\n", 1)[1]
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            start, end = text.find("{"), text.rfind("}")
            if start < 0 or end <= start:
                raise ProviderError(f"LLM 响应不是 JSON 对象: {text[:120]!r}")
            try:
                data = json.loads(text[start : end + 1])
            except json.JSONDecodeError as exc:
                raise ProviderError(f"LLM 响应不是合法 JSON: {text[:120]!r}") from exc
        if not isinstance(data, dict):
            raise ProviderError("LLM 步骤必须是 JSON 对象")
        return data

    @staticmethod
    def _usage_from_response(response: Mapping[str, Any]) -> Usage:
        """把 OpenAI 的 prompt_tokens / completion_tokens 转成 Usage。"""
        raw = response.get("usage") or {}
        return Usage(
            input_tokens=int(raw.get("prompt_tokens") or 0),
            output_tokens=int(raw.get("completion_tokens") or 0),
        )

    @staticmethod
    def event_from_step(
        raw: Mapping[str, Any], step: int, usage: Usage, trace_id: str
    ) -> GuardEvent:
        """把一步 LLM 输出 + 真实 usage 转成 GuardEvent。"""
        tool_raw = raw.get("tool") or {}
        out_raw = raw.get("output") or {}
        tool = ToolCall(
            kind=str(tool_raw.get("kind") or COMPUTE),
            name=str(tool_raw.get("name") or "llm.step"),
            args=dict(tool_raw.get("args") or {}),
            origin=str(tool_raw.get("origin") or INTERNAL),
        )
        output = Output(
            text=str(out_raw.get("text") or ""),
            status=str(out_raw.get("status") or "complete"),
            data=dict(out_raw.get("data") or {}),
        )
        return GuardEvent(
            step=step,
            tool=tool,
            output=output,
            usage=usage,
            world_delta=dict(raw.get("world_delta") or {}),
            rationale=str(raw.get("rationale") or ""),
            trace_id=trace_id,
            pending_streak=int(raw.get("pending_streak") or 0),
        )

    # ---------------------------- Provider 接口 ---------------------------- #
    def trajectory(self, scenario: str) -> List[GuardEvent]:
        """显式方法：按需发起 LLM 调用并返回轨迹；未配置时直接降级。"""
        self._require_configured()
        trace_id = "TRC-" + uuid.uuid4().hex[:12]
        messages: List[Dict[str, str]] = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": self.task_fingerprint_text(scenario)},
        ]
        events: List[GuardEvent] = []
        for step in range(1, self.max_steps + 1):
            response = self._chat_completion(messages)
            raw = self._parse_content(response)
            usage = self._usage_from_response(response)
            events.append(self.event_from_step(raw, step, usage, trace_id))
            messages.append(
                {"role": "assistant", "content": json.dumps(raw, ensure_ascii=False)}
            )
            if raw.get("done") is True:
                break
            if events[-1].output.status == "error":
                break
        return events

    def task_fingerprint_text(self, scenario: str) -> str:
        """真实 provider 的 scenario 即任务描述本身。"""
        return scenario.strip() if scenario and scenario.strip() else "完成用户交付的业务任务"

    def scenarios(self) -> List[str]:
        """真实端点没有固定脚本场景；调用方传入任意任务描述。"""
        return ["default"]


class LiteLLMRouterProvider(OpenAICompatProvider):
    """对接 LiteLLM 代理（OpenAI 兼容端点），计费模型可与实际路由模型分离。"""

    def __init__(
        self,
        base_url: str = "",
        api_key: str = "",
        model: str = "gpt-4o-mini",
        *,
        cost_model: Optional[str] = None,
        timeout: float = 20.0,
        max_steps: int = 12,
        transport: Optional[Transport] = None,
    ) -> None:
        super().__init__(
            base_url=base_url,
            api_key=api_key,
            model=model,
            timeout=timeout,
            max_steps=max_steps,
            transport=transport,
        )
        # LiteLLM 路由名可能是别名（如 "openai/gpt-4o-mini"），计费用 prices.json 中的规范名
        self.cost_model = cost_model or model

    def cost_of(self, usage: Usage) -> float:
        """按计费模型名计算本次 LiteLLM 调用成本。"""
        return usage_to_cost(usage, self.cost_model)


def from_env(
    env: Optional[Mapping[str, str]] = None, *, kind: str = "openai"
) -> Optional[OpenAICompatProvider]:
    """从环境变量构造真实 provider；配置不全时返回 None（不触网）。

    Args:
        env: 可注入的环境映射，缺省读取 ``os.environ``。
        kind: ``"openai"``（默认）或 ``"litellm"``。
    """
    src: Mapping[str, str] = os.environ if env is None else env
    base = (src.get("SENTINEL_LLM_BASE_URL") or "").strip()
    key = (src.get("SENTINEL_LLM_API_KEY") or "").strip()
    model = (src.get("SENTINEL_LLM_MODEL") or "").strip()
    if not (base and key and model):
        return None
    normalized = kind.lower()
    if normalized in {"litellm", "router"}:
        return LiteLLMRouterProvider(base_url=base, api_key=key, model=model)
    if normalized != "openai":
        raise ValueError(f"未知 provider 类型: {kind}")
    return OpenAICompatProvider(base_url=base, api_key=key, model=model)
