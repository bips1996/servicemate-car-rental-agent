"""OpenAI-compatible chat-completions adapter using only Python's standard library."""
import json
import os
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

from .schema import validate_extraction, OutputValidationError
from .runlog import append_event
from .context import within_input_guard


class ModelCallError(RuntimeError):
    def __init__(self, message, usage=None):
        super().__init__(message)
        self.usage = usage or {}


def extract_with_model(text, *, base_url=None, model=None, api_key=None,
                       prompt_path="prompts/system_v3.txt", log_path=None,
                       case_id="manual", run_id="local", temperature=0.0):
    base_url = (base_url or os.getenv("LLM_BASE_URL", "")).rstrip("/")
    model = model or os.getenv("LLM_MODEL", "")
    api_key = api_key if api_key is not None else os.getenv("LLM_API_KEY", "")
    if not base_url or not model:
        raise ModelCallError("Set LLM_BASE_URL and LLM_MODEL to use a model endpoint")
    if not within_input_guard(text):
        raise ModelCallError("User turn exceeds the configured context input guard")
    prompt = Path(prompt_path).read_text(encoding="utf-8")
    prompt_version = Path(prompt_path).stem
    messages = [{"role": "system", "content": prompt}, {"role": "user", "content": text}]
    headers = {"Content-Type": "application/json"}
    if api_key or "127.0.0.1" in base_url or "localhost" in base_url:
        headers["Authorization"] = "Bearer " + (api_key or "ollama")
    is_local_ollama = "127.0.0.1" in base_url or "localhost" in base_url
    if is_local_ollama:
        endpoint = base_url + "/api/chat"
        payload = {"model": model, "stream": False, "format": "json", "think": False,
                   "messages": messages, "options": {"temperature": temperature, "num_predict": 400}}
    else:
        endpoint = base_url + "/v1/chat/completions"
        payload = {"model": model, "temperature": temperature, "max_tokens": 400,
                   "response_format": {"type": "json_object"}, "messages": messages}
    request = Request(endpoint, data=json.dumps(payload).encode("utf-8"),
                      headers=headers, method="POST")
    start = time.perf_counter()
    error = None
    response = None
    try:
        with urlopen(request, timeout=90) as result:
            response = json.loads(result.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        error = type(exc).__name__
    latency_ms = int((time.perf_counter() - start) * 1000)
    if error:
        if log_path:
            append_event(log_path, run_id=run_id, case_id=case_id, event="llm_call",
                         component="model_adapter", model_id=model, prompt_version=prompt_version,
                         latency_ms=latency_ms, result_code="error:" + error)
        raise ModelCallError("Model endpoint call failed (%s)" % error,
                             {"model_id":model,"input_tokens":None,"output_tokens":None,
                              "latency_ms":latency_ms})
    usage = response.get("usage", {})
    input_tokens = usage.get("prompt_tokens", response.get("prompt_eval_count"))
    output_tokens = usage.get("completion_tokens", response.get("eval_count"))
    try:
        content = (response["message"]["content"] if is_local_ollama
                   else response["choices"][0]["message"]["content"])
        extracted = validate_extraction(json.loads(content))
    except (KeyError, IndexError, TypeError, json.JSONDecodeError, OutputValidationError) as exc:
        if log_path:
            append_event(log_path, run_id=run_id, case_id=case_id, event="llm_call",
                         component="model_adapter", model_id=model, prompt_version=prompt_version,
                         input_tokens=input_tokens, output_tokens=output_tokens,
                         latency_ms=latency_ms, result_code="invalid_structured_output")
        raise ModelCallError("Model returned invalid structured output",
            {"model_id":model,"input_tokens":input_tokens,"output_tokens":output_tokens,
             "latency_ms":latency_ms}) from exc
    if log_path:
        append_event(log_path, run_id=run_id, case_id=case_id, event="llm_call",
                     component="model_adapter", model_id=model, prompt_version=prompt_version,
                     input_tokens=input_tokens, output_tokens=output_tokens,
                     latency_ms=latency_ms, result_code="success")
    return extracted, {"input_tokens": input_tokens,
                       "output_tokens": output_tokens,
                       "latency_ms": latency_ms, "model_id": model}
