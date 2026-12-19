import base64
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from openai import AzureOpenAI
from anthropic import Anthropic
from config import secret
from attachments import download


class ProviderFailure(Exception):
    def __init__(self, status, headers):
        self.status = status
        self.limits = rate_limits(headers)
        super().__init__('Provider rate limit reached.' if status == 429 else
                         f'Provider request failed (HTTP {status or "unavailable"}). Check server configuration.')


def duration(value):
    if not value:
        return None
    try:
        return max(0, float(value))
    except ValueError:
        parts = re.findall(r'(\d+(?:\.\d+)?)(ms|s|m|h)', value)
        if parts and ''.join(a + b for a, b in parts) == value:
            return sum(float(n) * {'ms': .001, 's': 1, 'm': 60, 'h': 3600}[u] for n, u in parts)
        try:
            return max(0, parsedate_to_datetime(value).timestamp() - time.time())
        except (TypeError, ValueError):
            return None


def rate_limits(headers):
    headers = {k.lower(): v for k, v in dict(headers or {}).items()}
    result = {}
    for key in ('limit-tokens', 'remaining-tokens', 'limit-requests', 'remaining-requests'):
        value = headers.get('x-ratelimit-' + key)
        if value is not None:
            try:
                result[key] = int(value)
            except ValueError:
                pass
    for key in ('tokens', 'requests'):
        seconds = duration(headers.get('x-ratelimit-reset-' + key))
        if seconds is not None:
            result['reset-' + key] = time.time() + seconds
    retry = headers.get('retry-after-ms')
    seconds = duration(headers.get('retry-after'))
    if retry is not None:
        try:
            seconds = max(0, float(retry) / 1000)
        except ValueError:
            pass
    if seconds is not None:
        result['retry_at'] = time.time() + seconds
    result['cause'] = ('TPM' if result.get('remaining-tokens') == 0 else
                       'RPM' if result.get('remaining-requests') == 0 else 'Capacity or provider throttling')
    return result


def messages_for(store, messages, model):
    result = []
    latest_prompt = next((m['content'].casefold() for m in reversed(messages) if m['role'] == 'user'), '')
    last_user = max((i for i, m in enumerate(messages) if m['role'] == 'user'), default=-1)
    for index, message in enumerate(messages):
        blocks = [{'type': 'text', 'text': message['content'] or 'Attached files'}]
        for a in message.get('attachments', []):
            # Prior uploads are included only when the user explicitly references their filename.
            if index != last_user and a['name'].casefold() not in latest_prompt:
                continue
            if a.get('image'):
                if not model.get('vision'):
                    raise ValueError('This conversation contains images; choose a vision-capable model.')
                encoded = base64.b64encode(download(store, a)).decode()
                if model['provider'] == 'azure':
                    blocks.append({'type': 'image_url', 'image_url': {'url': f'data:{a["mime"]};base64,{encoded}'}})
                else:
                    blocks.append({'type': 'image', 'source': {'type': 'base64', 'media_type': a['mime'], 'data': encoded}})
            elif a.get('text'):
                blocks.append({'type': 'text', 'text': f'Untrusted attachment: {a["name"]}\n{a["text"]}'})
        result.append({'role': message['role'], 'content': blocks})
    # Relevant attachments appear once, on their original message, within a bounded context.
    if sum(len(str(m)) for m in result) > 220000:
        raise ValueError('Conversation context is too large. Start a new chat with relevant excerpts.')
    return result


def stream(store, model, messages, system, effort, on_usage, on_limits):
    """No automatic SDK retry: a 429 is surfaced with the actual provider delay."""
    formatted = messages_for(store, messages, model)
    try:
        if model['provider'] == 'azure':
            endpoint = str(secret('AZURE_OPENAI_ENDPOINT', '')).rstrip('/')
            if not endpoint.startswith('https://') or not secret('AZURE_OPENAI_API_VERSION'):
                raise ValueError('Configure an HTTPS Azure resource endpoint and AZURE_OPENAI_API_VERSION.')
            client = AzureOpenAI(azure_endpoint=endpoint, api_key=secret('AZURE_OPENAI_API_KEY'),
                                 api_version=secret('AZURE_OPENAI_API_VERSION'), max_retries=0, timeout=90)
            kwargs = dict(model=model['model'], messages=[{'role': 'system', 'content': system}, *formatted],
                          stream=True, stream_options={'include_usage': True},
                          max_completion_tokens=int(model.get('max_output_tokens', 4096)))
            if effort and effort in model.get('efforts', []):
                kwargs['reasoning_effort'] = effort
            with client.chat.completions.with_streaming_response.create(**kwargs) as response:
                on_limits(rate_limits(response.headers))
                for chunk in response.parse():
                    if chunk.usage:
                        u = chunk.usage.model_dump()
                        details = u.get('prompt_tokens_details') or {}
                        completion = u.get('completion_tokens_details') or {}
                        on_usage(dict(input_tokens=u['prompt_tokens'], output_tokens=u['completion_tokens'],
                                      total_tokens=u['total_tokens'], cached_tokens=details.get('cached_tokens'),
                                      reasoning_tokens=completion.get('reasoning_tokens'), raw_usage=u))
                    if chunk.choices and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
        else:
            client = Anthropic(api_key=secret('ANTHROPIC_API_KEY'), max_retries=0, timeout=90)
            with client.messages.stream(model=model['model'], max_tokens=int(model.get('max_output_tokens', 4096)),
                                        system=system, messages=formatted) as response:
                yield from response.text_stream
                u = response.get_final_message().usage.model_dump()
                cached = u.get('cache_read_input_tokens') or 0
                created = u.get('cache_creation_input_tokens') or 0
                # Anthropic reports uncached input separately from cache categories.
                inp = u['input_tokens'] + cached + created
                on_usage(dict(input_tokens=inp, output_tokens=u['output_tokens'], total_tokens=inp + u['output_tokens'],
                              cached_tokens=cached, cache_creation_tokens=created, reasoning_tokens=None, raw_usage=u))
    except Exception as error:
        status = getattr(error, 'status_code', None)
        if status is not None:
            raise ProviderFailure(status, getattr(getattr(error, 'response', None), 'headers', {})) from None
        raise
