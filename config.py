"""Server-only configuration. Environment takes precedence over Streamlit secrets."""
import json
import os
import streamlit as st
from dotenv import load_dotenv
load_dotenv()


def secret(name, default=None):
    if name in os.environ:
        return os.environ[name]
    try:
        return st.secrets.get(name, default)
    except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        return default


def models():
    raw = secret('AI_MODELS_JSON', '[]')
    configured = json.loads(raw) if isinstance(raw, str) else list(raw)
    if not configured:
        for key in ('AZURE_SOL_DEPLOYMENT', 'AZURE_ASTRA_DEPLOYMENT'):
            deployment = secret(key)
            if deployment:
                configured.append(dict(id=deployment, label=deployment, provider='azure', model=deployment,
                                       vision=False, efforts=[]))
        for name in str(secret('CLAUDE_MODELS', '')).split(','):
            if name.strip():
                configured.append(dict(id=name.strip(), label=name.strip(), provider='anthropic',
                                       model=name.strip(), vision=False, efforts=[]))
    ids = set()
    for model in configured:
        if model['id'] in ids or model['provider'] not in ('azure', 'anthropic'):
            raise ValueError('Model IDs must be unique and providers must be azure or anthropic.')
        ids.add(model['id'])
        model.setdefault('label', model['model'])
        model.setdefault('vision', False)
        model.setdefault('efforts', [])
        if any(e not in ('low', 'medium', 'high', 'xhigh') for e in model['efforts']):
            raise ValueError('Unsupported reasoning effort in configuration.')
        if model['provider'] == 'anthropic' and model['efforts']:
            raise ValueError('Claude reasoning controls require a model-specific adapter; leave efforts empty.')
    return configured


DEFAULT_ADMIN = dict(azure_monthly=25, anthropic_monthly=6, combined_daily=5,
                     thresholds=[70, 85, 95, 100], hard_limits=False, anomaly_ratio=2,
                     pricing={})
DEFAULT_PREFS = dict(theme='System', accent='#6175de', font_size=16, memory_enabled=False,
                     custom_instructions='', language='English', response_style='Clear and concise',
                     default_model='', default_effort='', notifications=True)
