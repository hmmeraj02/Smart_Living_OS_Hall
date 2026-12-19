# -*- coding: utf-8 -*-
"""Provider abstraction for grounded tool-calling.

Exposes a single entry point ``chat_with_tools(config, system_prompt,
user_message, tool_schemas, dispatch)`` that runs a bounded tool-calling loop
against the configured provider and returns a final natural-language string.

Providers:
  * google  -> google.generativeai 0.8.x (manual function-calling)
  * openai  -> openai >= 1.0 client
  * local   -> openai client pointed at an OpenAI-compatible base_url

The neutral ``tool_schemas`` are OpenAI-style ``{"type":"function",
"function":{...}}`` dicts (produced by ``ai.tools.get_tool_schemas``). The
Gemini adapter converts them to ``genai.protos`` declarations.

``dispatch`` is a callable ``(name, args_dict) -> json-serialisable result``.
Errors are normalised to a safe chat string; the API key is never logged or
echoed.
"""
import json
import logging

from odoo import api, models, _

_logger = logging.getLogger(__name__)

# Optional new SDK (kept behind a shim during transition; not required).
try:  # pragma: no cover - import guard
    from google import genai as google_genai  # noqa: F401  new google-genai
except Exception:  # noqa: BLE001
    google_genai = None

try:  # pragma: no cover - import guard
    import google.generativeai as genai  # deprecated but installed (0.8.x)
except Exception:  # noqa: BLE001
    genai = None

try:  # pragma: no cover - import guard
    from openai import OpenAI
except Exception:  # noqa: BLE001
    OpenAI = None

MAX_TOOL_ROUNDS = 4
# Cap how many prior conversation turns (plain user/assistant texts) are
# replayed for follow-up context.
MAX_HISTORY_TURNS = 6
# NB: a given API key only sees some models. gemini-2.0-flash was shut down
# 2026-06-01, so default to the current workhorse. Set 'gemini-2.5-flash-lite'
# on ai.config for the cheapest option.
DEFAULT_GEMINI_MODEL = 'gemini-2.5-flash'
DEFAULT_OPENAI_MODEL = 'gpt-4o-mini'

_GEMINI_TYPE_MAP = {
    'string': 'STRING', 'integer': 'INTEGER', 'number': 'NUMBER',
    'boolean': 'BOOLEAN', 'array': 'ARRAY', 'object': 'OBJECT',
}


class AIProviders(models.AbstractModel):
    _name = 'ai.providers'
    _description = 'AI Assistant Provider Abstraction'

    # ------------------------------------------------------------------ #
    #  PUBLIC ENTRY POINT
    # ------------------------------------------------------------------ #
    @api.model
    def chat_with_tools(self, config, system_prompt, user_message,
                        tool_schemas, dispatch, history=None):
        provider = config.api_provider
        history = self._sanitize_history(history)
        try:
            if provider == 'google':
                return self._chat_gemini(config, system_prompt, user_message,
                                         tool_schemas, dispatch, history)
            if provider in ('openai', 'local'):
                return self._chat_openai(config, system_prompt, user_message,
                                         tool_schemas, dispatch, history)
            return _("The AI provider '%s' is not supported for grounded "
                     "answers.") % provider
        except Exception as exc:  # noqa: BLE001
            msg = self._scrub(str(exc), config)
            _logger.exception("ai.providers chat failed: %s", msg)
            return self._friendly_error(msg, provider)

    @staticmethod
    def _sanitize_history(history):
        """Normalise prior turns to a bounded list of plain text messages.

        Accepts ``[{'role': 'user'|'assistant', 'content': str}, ...]`` and
        returns at most the last ``MAX_HISTORY_TURNS`` entries with non-empty
        text. Anything malformed is dropped — tool internals never enter here.
        """
        if not history:
            return []
        clean = []
        for turn in history:
            if not isinstance(turn, dict):
                continue
            role = turn.get('role')
            content = turn.get('content')
            if role not in ('user', 'assistant'):
                continue
            if not isinstance(content, str) or not content.strip():
                continue
            clean.append({'role': role, 'content': content.strip()})
        return clean[-MAX_HISTORY_TURNS:]

    @staticmethod
    def _friendly_error(msg, provider):
        """Turn a raw provider exception into an actionable chat message."""
        low = msg.lower()
        if 'quota' in low or 'resourceexhausted' in low or '429' in low \
                or 'free_tier' in low or 'limit: 0' in low:
            return _("The AI provider rejected the request: API quota exceeded. "
                     "This key has no usable quota (the free tier may be "
                     "unavailable in your region). Enable billing / pay-as-you-go "
                     "on the provider project, or use a key that has quota.")
        if 'permission' in low or 'api key' in low or 'api_key' in low \
                or 'unauthenticated' in low or '401' in low or '403' in low:
            return _("The AI provider rejected the API key (auth/permission). "
                     "Check the key and that the API is enabled for it.")
        if 'not found' in low or '404' in low:
            return _("The configured AI model was not found for this key. "
                     "Set 'Model Name' to a model your key can access "
                     "(e.g. gemini-2.0-flash or gemini-2.5-flash).")
        return _("Sorry, I had trouble reaching the AI service. Please try again.")

    # ------------------------------------------------------------------ #
    #  GEMINI (google.generativeai 0.8.x)
    # ------------------------------------------------------------------ #
    def _chat_gemini(self, config, system_prompt, user_message, tool_schemas,
                     dispatch, history=None):
        if genai is None:
            return _("The Google Generative AI library is not installed.")
        protos = genai.protos
        genai.configure(api_key=config.api_key)

        declarations = [self._to_gemini_declaration(t['function'], protos)
                        for t in tool_schemas]
        tool = protos.Tool(function_declarations=declarations)
        model = genai.GenerativeModel(
            self._gemini_model_name(config),
            tools=[tool],
            system_instruction=system_prompt,
        )
        gemini_history = self._gemini_history(protos, history)
        chat = model.start_chat(history=gemini_history)
        response = chat.send_message(user_message)

        for _round in range(MAX_TOOL_ROUNDS):
            calls = self._gemini_function_calls(response)
            if not calls:
                return self._gemini_text(response) or _(
                    "I could not find an answer to that.")
            replies = []
            for fc in calls:
                args = {k: self._gemini_value(v) for k, v in fc.args.items()}
                result = dispatch(fc.name, args)
                replies.append(protos.Part(
                    function_response=protos.FunctionResponse(
                        name=fc.name, response={'result': result})))
            response = chat.send_message(replies)

        # Round budget exhausted — return whatever text we have.
        return self._gemini_text(response) or _(
            "I gathered the data but couldn't compose a final answer.")

    @staticmethod
    def _gemini_history(protos, history):
        """Convert neutral turns to Gemini ``Content`` list (role 'model' for
        the assistant). Returns ``None`` when there is no history so behaviour
        is identical to before."""
        if not history:
            return None
        contents = []
        for turn in history:
            role = 'model' if turn['role'] == 'assistant' else 'user'
            contents.append(protos.Content(
                role=role,
                parts=[protos.Part(text=turn['content'])]))
        return contents

    @staticmethod
    def _gemini_function_calls(response):
        calls = []
        try:
            parts = response.candidates[0].content.parts
        except (IndexError, AttributeError):
            return calls
        for part in parts:
            fc = getattr(part, 'function_call', None)
            if fc and fc.name:
                calls.append(fc)
        return calls

    @staticmethod
    def _gemini_text(response):
        try:
            parts = response.candidates[0].content.parts
        except (IndexError, AttributeError):
            return ''
        chunks = [p.text for p in parts if getattr(p, 'text', '')]
        return "".join(chunks).strip()

    @staticmethod
    def _gemini_value(value):
        """Coerce a proto arg value into a plain Python scalar/list/dict."""
        # Native scalars first (proto-plus MapComposite yields these directly).
        if value is None or isinstance(value, (bool, str, bytes)):
            return value
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(value) if value.is_integer() else value
        # protobuf struct Value wrapper (older code paths).
        try:
            from google.protobuf.struct_pb2 import Value  # noqa: WPS433
        except Exception:  # noqa: BLE001
            Value = None
        if Value is not None and isinstance(value, Value):
            kind = value.WhichOneof('kind')
            if kind == 'number_value':
                num = value.number_value
                return int(num) if num.is_integer() else num
            if kind == 'string_value':
                return value.string_value
            if kind == 'bool_value':
                return value.bool_value
            if kind == 'struct_value':
                return {k: AIProviders._gemini_value(v)
                        for k, v in value.struct_value.fields.items()}
            if kind == 'list_value':
                return [AIProviders._gemini_value(v)
                        for v in value.list_value.values]
            return None
        # Mapping-like (nested object args).
        if hasattr(value, 'items'):
            return {k: AIProviders._gemini_value(v) for k, v in value.items()}
        # Repeated / list-like (but never a str, handled above).
        try:
            return [AIProviders._gemini_value(v) for v in value]
        except TypeError:
            return value

    def _to_gemini_declaration(self, fn, protos):
        params = fn.get('parameters') or {'type': 'object', 'properties': {}}
        return protos.FunctionDeclaration(
            name=fn['name'],
            description=fn.get('description', ''),
            parameters=self._to_gemini_schema(params, protos),
        )

    def _to_gemini_schema(self, js, protos):
        # Gemini's proto Schema has no union type. For an OpenAI ``oneOf``/
        # ``anyOf`` (used for "string OR list of enum"), pick the scalar branch
        # so the enum constraint survives; the dispatcher still accepts a list.
        if js.get('oneOf') or js.get('anyOf'):
            branches = js.get('oneOf') or js.get('anyOf')
            chosen = next((b for b in branches if b.get('type') != 'array'),
                          branches[0])
            merged = dict(chosen)
            if js.get('description') and not merged.get('description'):
                merged['description'] = js['description']
            return self._to_gemini_schema(merged, protos)
        jtype = js.get('type', 'string')
        kwargs = {'type_': getattr(protos.Type,
                                   _GEMINI_TYPE_MAP.get(jtype, 'STRING'))}
        if js.get('description'):
            kwargs['description'] = js['description']
        if js.get('enum'):
            kwargs['enum'] = [str(v) for v in js['enum']]
        if jtype == 'object':
            props = {k: self._to_gemini_schema(v, protos)
                     for k, v in (js.get('properties') or {}).items()}
            if props:
                kwargs['properties'] = props
            if js.get('required'):
                kwargs['required'] = js['required']
        if jtype == 'array' and js.get('items'):
            kwargs['items'] = self._to_gemini_schema(js['items'], protos)
        return protos.Schema(**kwargs)

    @staticmethod
    def _gemini_model_name(config):
        name = (config.model_name or '').strip()
        if not name or not name.lower().startswith('gemini'):
            return DEFAULT_GEMINI_MODEL
        return name

    # ------------------------------------------------------------------ #
    #  OPENAI (>=1.0) and LOCAL (OpenAI-compatible)
    # ------------------------------------------------------------------ #
    def _chat_openai(self, config, system_prompt, user_message, tool_schemas,
                     dispatch, history=None):
        if OpenAI is None:
            return _("The OpenAI library is not installed.")
        base_url = config.api_endpoint if config.api_provider == 'local' else None
        # The legacy default endpoint is a chat-completions URL, not a base_url.
        if base_url and base_url.rstrip('/').endswith('/chat/completions'):
            base_url = None
        client = OpenAI(api_key=config.api_key, base_url=base_url or None)
        model = self._openai_model_name(config)

        messages = [{'role': 'system', 'content': system_prompt}]
        # Prior turns sit between the system message and the current user turn.
        for turn in (history or []):
            messages.append({'role': turn['role'], 'content': turn['content']})
        messages.append({'role': 'user', 'content': user_message})

        for _round in range(MAX_TOOL_ROUNDS):
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                tools=tool_schemas,
                tool_choice='auto',
                temperature=config.temperature,
                max_tokens=config.max_tokens,
            )
            msg = resp.choices[0].message
            if not msg.tool_calls:
                return (msg.content or '').strip() or _(
                    "I could not find an answer to that.")
            messages.append({
                'role': 'assistant',
                'content': msg.content or '',
                'tool_calls': [{
                    'id': c.id, 'type': 'function',
                    'function': {'name': c.function.name,
                                 'arguments': c.function.arguments},
                } for c in msg.tool_calls],
            })
            for call in msg.tool_calls:
                try:
                    args = json.loads(call.function.arguments or '{}')
                except (ValueError, TypeError):
                    args = {}
                result = dispatch(call.function.name, args)
                messages.append({
                    'role': 'tool',
                    'tool_call_id': call.id,
                    'content': json.dumps(result, default=str),
                })

        # Final round budget exhausted — ask once more without tools.
        resp = client.chat.completions.create(
            model=model, messages=messages,
            temperature=config.temperature, max_tokens=config.max_tokens)
        return (resp.choices[0].message.content or '').strip() or _(
            "I gathered the data but couldn't compose a final answer.")

    @staticmethod
    def _openai_model_name(config):
        name = (config.model_name or '').strip()
        if config.api_provider == 'local':
            return name or DEFAULT_OPENAI_MODEL
        # Guard against the leftover gemini value on an OpenAI config.
        if not name or name.lower().startswith('gemini'):
            return DEFAULT_OPENAI_MODEL
        return name

    # ------------------------------------------------------------------ #
    #  SAFETY
    # ------------------------------------------------------------------ #
    @staticmethod
    def _scrub(text, config):
        """Never let the API key appear in a log line."""
        key = config.api_key or ''
        if key and key in text:
            return text.replace(key, '***')
        return text
