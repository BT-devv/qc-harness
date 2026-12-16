# playbook → đã gộp vào pack `qc`

Tài liệu phương pháp trước đây ở thư mục này nay nằm trong `references/` của skill dùng nó, để khi
`qc-harness host install` cài skill vào repo của bạn thì tài liệu đi kèm và link không gãy.

| Trước | Nay |
|---|---|
| `skills/data-impact-analysis/` | `qc_harness/packs/qc/skills/pam-qc-data-impact/references/method.md` |
| `templates/data-flow-map.md` | `qc_harness/packs/qc/skills/pam-qc-data-impact/references/data-flow-map-template.md` |
| `skills/data-driven-execution/` | `qc_harness/packs/qc/skills/pam-qc-execution/references/data-driven-execution.md` |
| `knowledge/forbidden-host-network-guard.md` | `qc_harness/packs/qc/skills/pam-qc-execution/references/forbidden-host-network-guard.md` |
| `agents/impact-coverage-reviewer.md` | `qc_harness/packs/qc/skills/pam-qc-evidence-review/references/impact-coverage-reviewer.md` + subagent `qc_harness/packs/qc/agents/impact-coverage-reviewer.md` |
| `checklists/missed-case-postmortem.md` | `qc_harness/packs/qc/skills/pam-qc-test-planning/references/missed-case-postmortem.md` |
| `checklists/ui-ux-review.md` | `qc_harness/packs/qc/skills/pam-qc-test-planning/references/ui-ux-review.md` |
| — | `qc_harness/packs/qc/skills/pam-qc-test-planning/references/regression-by-touched-area.md` |

Đồng bộ từ một kho phương pháp nội bộ: `python3 scripts/sync_core_docs.py <thư mục nguồn>`, rồi chạy
`python3 -m qc_harness.security.leak .` trước khi commit.
