from datetime import datetime, timedelta, timezone


def estimate(usage, pricing):
    if not usage or not pricing or 'input' not in pricing or 'output' not in pricing:
        return None
    cached = usage.get('cached_tokens') or 0
    created = usage.get('cache_creation_tokens') or 0
    if cached and 'cached_input' not in pricing or created and 'cache_creation' not in pricing:
        return None
    # Reasoning is included in output tokens; never double-charge it.
    return ((usage['input_tokens'] - cached - created) * pricing['input'] +
            usage['output_tokens'] * pricing['output'] + cached * pricing.get('cached_input', 0) +
            created * pricing.get('cache_creation', 0)) / 1000000


def timestamp(row):
    return datetime.fromisoformat(row['created_at'].replace('Z', '+00:00'))


def since(rows, start, end=None):
    return [r for r in rows if timestamp(r) >= start and (end is None or timestamp(r) < end)]


def total(rows, field):
    return sum(r.get(field) or 0 for r in rows)


def warnings(rows, config):
    now = datetime.now(timezone.utc)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month = day.replace(day=1)
    alerts = []
    budgets = [('Combined daily', since(rows, day), config['combined_daily'])]
    for provider in ('azure', 'anthropic'):
        budgets.append((provider.title() + ' monthly', [r for r in since(rows, month) if r['provider'] == provider],
                        config[provider + '_monthly']))
    reached = False
    for label, selected, budget in budgets:
        cost = total(selected, 'estimated_cost')
        percent = cost / budget * 100 if budget > 0 else (100 if cost else 0)
        crossed = [t for t in config['thresholds'] if percent >= t]
        if crossed:
            alerts.append(f'{label}: {percent:.0f}% of ${budget:.2f} estimated API budget used.')
        reached |= percent >= 100
        if any(r.get('estimated_cost') is None for r in selected):
            alerts.append(f'{label}: unpriced requests exist; budget totals are incomplete.')
    today = since(rows, day)
    yesterday = since(rows, day - timedelta(days=1), now - timedelta(days=1))
    week = day - timedelta(days=day.weekday())
    pairs = [('Today versus yesterday at this time', today, yesterday),
             ('This week versus the previous comparable week', since(rows, week),
              since(rows, week - timedelta(days=7), now - timedelta(days=7)))]
    for label, current, prior in pairs:
        baseline = total(prior, 'total_tokens')
        if baseline > 0 and total(current, 'total_tokens') >= baseline * config['anomaly_ratio']:
            by_model = {}
            for row in current:
                by_model[row['model']] = by_model.get(row['model'], 0) + (row.get('total_tokens') or 0)
            alerts.append(f'{label}: token growth exceeds {config["anomaly_ratio"]}×. Largest contributor: {max(by_model, key=by_model.get)}.')
    return alerts, reached


def hard_limit_reached(rows, config, provider):
    now = datetime.now(timezone.utc)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    monthly = [r for r in since(rows, day.replace(day=1)) if r['provider'] == provider]
    return (total(since(rows, day), 'estimated_cost') >= config['combined_daily'] or
            total(monthly, 'estimated_cost') >= config[provider + '_monthly'])
