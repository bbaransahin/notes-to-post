import base64
import json
import logging
import time
import httpx
from jsonschema import validate, ValidationError

log = logging.getLogger(__name__)


class Usage:
    def __init__(self):
        self.calls = []

    def add(self, data, requested):
        usage = data.get('usage') or {}
        self.calls.append({'model': data.get('model'), 'requested_model':requested,
                           'tokens_input': usage.get('prompt_tokens'),
                           'tokens_output': usage.get('completion_tokens')})
        if not usage or 'model' not in data:
            log.warning('Provider omitted usage or actual model identifier; requested model recorded separately')

    def fields(self):
        if not self.calls:
            return {}
        fields = {}
        models = list(dict.fromkeys(c['model'] for c in self.calls if c.get('model')))
        if models:
            fields['model'] = ', '.join(models)
        if any(not c.get('model') for c in self.calls):
            log.warning('Actual model identifier unavailable for one or more calls')
        for key in ('tokens_input', 'tokens_output'):
            if all(isinstance(c[key], int) and c[key] >= 0 for c in self.calls):
                fields[key] = sum(c[key] for c in self.calls)
            else:
                log.warning('Aggregate %s unavailable: at least one call omitted usage', key)
        return fields


class ModelClient:
    def __init__(self, config, usage):
        self.config, self.usage = config, usage

    def structured(self, system, payload, schema, model, images=()):
        text = json.dumps(payload, ensure_ascii=False)
        if len(text) > 100000:
            raise ValueError('Model context exceeds local character budget')
        content = [{'type': 'text', 'text': text}]
        for image in images:
            content.append({'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + base64.b64encode(image).decode()}})
        messages = [{'role':'system','content':system}, {'role':'user','content':content}]
        # JSON Schema and image_url are documented for Meta Chat Completions.
        body = {'model': model, 'messages': messages, 'max_tokens': self.config.output_tokens,
                'response_format': {'type':'json_schema','json_schema': {'name':'study_content','schema':schema}}}
        for attempt in range(self.config.retries + 1):
            try:
                with httpx.Client(timeout=self.config.api_timeout, trust_env=False) as client:
                    response = client.post(self.config.api_base + '/chat/completions',
                                           headers={'Authorization': 'Bearer ' + self.config.api_key}, json=body)
                if response.status_code == 429 or response.status_code >= 500:
                    raise httpx.TransportError('Temporary Meta service error')
                if response.status_code >= 400:
                    raise RuntimeError(f'Meta API returned HTTP {response.status_code}; check model access and credentials')
                data = response.json()
                self.usage.add(data, model)  # Count even a malformed/truncated answer.
                choice = data['choices'][0]
                if choice.get('finish_reason') != 'stop':
                    raise ValueError('Model response incomplete or refused')
                result = json.loads(choice['message']['content'])
                validate(result, schema)
                return result
            except (httpx.TransportError, ValueError, KeyError, IndexError, ValidationError) as exc:
                if attempt == self.config.retries:
                    raise RuntimeError(f'Meta request failed after {attempt + 1} attempts ({type(exc).__name__}); no content published') from None
                log.warning('Retrying model call (%s)', type(exc).__name__)
                time.sleep(min(2 ** attempt, 8))
        raise RuntimeError('Unreachable retry state')
