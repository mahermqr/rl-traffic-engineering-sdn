#!/usr/bin/env python3
"""Write models/dqn_router_v5_range.json: per-feature range of the states the final D3QN was trained on.

Uses only the planner-labelled training data (logs/v4_dev/planner_data); see V4_PROTOCOL.md, amendment 7."""
import json
import os

from dev_load_support_check import BASE, training_range

if __name__ == '__main__':
    lo, hi = training_range()
    out = os.path.join(BASE, 'models', 'dqn_router_v5_range.json')
    with open(out, 'w', encoding='utf-8') as f:
        json.dump({'source': 'logs/v4_dev/planner_data (160 training instances)', 'min': [round(float(v), 6) for v in lo],
                   'max': [round(float(v), 6) for v in hi]}, f, indent=1)
    print('network peak utilisation range:', lo[20], hi[20], '->', out)
