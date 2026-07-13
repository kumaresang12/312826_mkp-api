def normalize(value, max_value):
    if max_value == 0:
        return 0.0
    return float(value) / float(max_value)


def calculate_top3(assets):
    if not assets:
        return []

    max_roi = max(float(getattr(a, "est_roi", 0) or 0) for a in assets)
    max_net = max(float(getattr(a, "est_net_val_per_month", 0) or 0) for a in assets)
    max_time = max(float(getattr(a, "est_time_per_month", 0) or 0) for a in assets)
    max_cost = max(float(getattr(a, "cost_per_exec", 0) or 0) for a in assets)

    scored = []

    for item in assets:
        roi = float(getattr(item, "est_roi", 0) or 0)
        net = float(getattr(item, "est_net_val_per_month", 0) or 0)
        time = float(getattr(item, "est_time_per_month", 0) or 0)
        cost = float(getattr(item, "cost_per_exec", 0) or 0)

        score = (
            normalize(roi, max_roi) * 0.3 +
            normalize(net, max_net) * 0.4 +
            normalize(time, max_time) * 0.2 -
            normalize(cost, max_cost) * 0.1
        )

        scored.append((item, score))

    scored.sort(key=lambda x: x[1], reverse=True)

    return [item for item, _ in scored[:3]]