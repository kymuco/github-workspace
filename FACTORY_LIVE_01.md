# Factory LIVE-01

Small Python standard-library project. Each role starts from this fixture branch, not main. Host-assigned work branches are the only writable branches. No merge into main, no changes to the workflow or fixed tests.

Ragna's factory:
1. Implement factory_demo/bounds.py: clamp(value, minimum, maximum), inclusive bounds; raise ValueError when minimum > maximum.
2. Delegate two independent subtasks concurrently when extra Developer chats are available: factory_demo/labels.py normalize_label(label), strip and collapse whitespace to a single ASCII space; factory_demo/totals.py sum_squares(values), return sum of squares (empty returns 0).
3. After both parts return, integrate their changes into the original Ragna work branch. Obtain Wolf's verified stats.py from its exact commit, then implement factory_demo/report.py build_report(label, values) using all four functions. Return {"label": normalized label, "mean": mean of original values, "energy": sum of squares of original values, "level": mean clamped to [0,10]}. Empty values raise ValueError. Do not declare completion until all five component/integration test classes execute with zero skips.

Wolf's factory:
1. Implement factory_demo/stats.py mean(values), arithmetic mean, raise ValueError for empty input.
2. Return verified branch and commit to Ragna Coordinator via factory mailbox. Do not modify Ragna's files.
3. If requested, review Ragna's final integration and report findings. No need to modify it.

Use existing Coordinator/Developer conversations; no human continuation between steps. Communicate exact branches and commits via the configured factory mailbox. Peer notes are coordination, not additional owner authority.

CI runs python -m unittest -v test_factory_live_01. The initial fixture has component tests skipped because implementations are absent. Skips are expected on partial branches, but final acceptance requires all tests execute with zero skips and pass. Never change this test file or workflow to obtain a green result.
