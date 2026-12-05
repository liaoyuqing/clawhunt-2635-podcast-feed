# 测试矩阵（用例 -> 验收标准）

由 docs/checks/pytest-sqlite.xml 与 docs/checks/pytest-postgres.xml 自动汇总。

| 环境 | 文件 | 用例 | 覆盖 | 结果 | 耗时(s) |
| --- | --- | --- | --- | --- | --- |
| PostgreSQL 16 | test_ac1_pagination.py | test_ac1_seed_size | AC1 翻页无重复无遗漏 | passed | 0.448 |
| PostgreSQL 16 | test_ac1_pagination.py | test_ac1_walk_pages_limit10 | AC1 翻页无重复无遗漏 | passed | 0.573 |
| PostgreSQL 16 | test_ac1_pagination.py | test_ac1_walk_pages_page_size_coprime | AC1 翻页无重复无遗漏 | passed | 0.758 |
| PostgreSQL 16 | test_ac1_pagination.py | test_ac1_walk_pages_limit30 | AC1 翻页无重复无遗漏 | passed | 0.284 |
| PostgreSQL 16 | test_ac1_pagination.py | test_ac1_column_filter_walk | AC1 翻页无重复无遗漏 | passed | 0.624 |
| PostgreSQL 16 | test_ac1_pagination.py | test_ac1_published_at_desc_strict | AC1 翻页无重复无遗漏 | passed | 0.504 |
| PostgreSQL 16 | test_ac1_pagination.py | test_ac1_shared_published_at_does_not_break_cursor | AC1 翻页无重复无遗漏 | passed | 1.695 |
| PostgreSQL 16 | test_ac2_cache.py | test_ac2_offline_episode_disappears_after_cache_warm | AC2 下架后缓存失效 | passed | 0.068 |
| PostgreSQL 16 | test_ac2_cache.py | test_ac2_offline_removed_from_every_page | AC2 下架后缓存失效 | passed | 1.171 |
| PostgreSQL 16 | test_ac2_cache.py | test_ac2_soft_delete_also_hides_episode | AC2 下架后缓存失效 | passed | 0.060 |
| PostgreSQL 16 | test_ac2_cache.py | test_ac2_publish_new_episode_shows_up_immediately | AC2 下架后缓存失效 | passed | 0.066 |
| PostgreSQL 16 | test_ac2_cache.py | test_ac2_columns_count_drops_after_offline | AC2 下架后缓存失效 | passed | 0.166 |
| PostgreSQL 16 | test_ac2_cache.py | test_ac2_no_column_cache_poisoning_between_columns | AC2 下架后缓存失效 | passed | 0.055 |
| PostgreSQL 16 | test_ac4_progress.py | test_ac4_guest_items_have_no_my_progress_key | AC4 访客无 my_progress | passed | 0.039 |
| PostgreSQL 16 | test_ac4_progress.py | test_ac4_guest_response_text_has_no_my_progress | AC4 访客无 my_progress | passed | 0.044 |
| PostgreSQL 16 | test_ac4_progress.py | test_ac4_guest_with_cursor_still_no_progress | AC4 访客无 my_progress | passed | 0.065 |
| PostgreSQL 16 | test_ac4_progress.py | test_ac4_guest_cache_does_not_leak_progress | AC4 访客无 my_progress | passed | 0.070 |
| PostgreSQL 16 | test_ac4_progress.py | test_ac4_authenticated_returns_progress_key_on_every_item | AC4 访客无 my_progress | passed | 0.085 |
| PostgreSQL 16 | test_ac4_progress.py | test_ac4_progress_is_batched_not_n_plus_one | AC4 访客无 my_progress | passed | 0.102 |
| PostgreSQL 16 | test_ac4_progress.py | test_ac4_unauthorized_token_rejected | AC4 访客无 my_progress | passed | 0.029 |
| PostgreSQL 16 | test_contract_whitelist.py | test_contract_episode_field_set_is_exactly_the_whitelist | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.042 |
| PostgreSQL 16 | test_contract_whitelist.py | test_contract_guest_keys_and_no_contact_info | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.040 |
| PostgreSQL 16 | test_contract_whitelist.py | test_contract_summary_and_internal_fields_not_exposed | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.044 |
| PostgreSQL 16 | test_contract_whitelist.py | test_contract_guests_capped_at_two | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.243 |
| PostgreSQL 16 | test_contract_whitelist.py | test_contract_sponsored_episode_carries_disclosure | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.044 |
| PostgreSQL 16 | test_contract_whitelist.py | test_contract_limit_default_and_cap | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.076 |
| PostgreSQL 16 | test_contract_whitelist.py | test_contract_invalid_cursor_returns_422 | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.036 |
| PostgreSQL 16 | test_contract_whitelist.py | test_contract_tampered_cursor_rejected | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.034 |
| PostgreSQL 16 | test_contract_whitelist.py | test_contract_columns_only_enabled | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.040 |
| PostgreSQL 16 | test_contract_whitelist.py | test_contract_openapi_documents_both_endpoints | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.039 |
| SQLite | test_ac1_pagination.py | test_ac1_seed_size | AC1 翻页无重复无遗漏 | passed | 0.387 |
| SQLite | test_ac1_pagination.py | test_ac1_walk_pages_limit10 | AC1 翻页无重复无遗漏 | passed | 0.327 |
| SQLite | test_ac1_pagination.py | test_ac1_walk_pages_page_size_coprime | AC1 翻页无重复无遗漏 | passed | 0.658 |
| SQLite | test_ac1_pagination.py | test_ac1_walk_pages_limit30 | AC1 翻页无重复无遗漏 | passed | 0.354 |
| SQLite | test_ac1_pagination.py | test_ac1_column_filter_walk | AC1 翻页无重复无遗漏 | passed | 0.643 |
| SQLite | test_ac1_pagination.py | test_ac1_published_at_desc_strict | AC1 翻页无重复无遗漏 | passed | 0.492 |
| SQLite | test_ac1_pagination.py | test_ac1_shared_published_at_does_not_break_cursor | AC1 翻页无重复无遗漏 | passed | 1.654 |
| SQLite | test_ac2_cache.py | test_ac2_offline_episode_disappears_after_cache_warm | AC2 下架后缓存失效 | passed | 0.078 |
| SQLite | test_ac2_cache.py | test_ac2_offline_removed_from_every_page | AC2 下架后缓存失效 | passed | 1.275 |
| SQLite | test_ac2_cache.py | test_ac2_soft_delete_also_hides_episode | AC2 下架后缓存失效 | passed | 0.057 |
| SQLite | test_ac2_cache.py | test_ac2_publish_new_episode_shows_up_immediately | AC2 下架后缓存失效 | passed | 0.066 |
| SQLite | test_ac2_cache.py | test_ac2_columns_count_drops_after_offline | AC2 下架后缓存失效 | passed | 0.067 |
| SQLite | test_ac2_cache.py | test_ac2_no_column_cache_poisoning_between_columns | AC2 下架后缓存失效 | passed | 0.053 |
| SQLite | test_ac4_progress.py | test_ac4_guest_items_have_no_my_progress_key | AC4 访客无 my_progress | passed | 0.040 |
| SQLite | test_ac4_progress.py | test_ac4_guest_response_text_has_no_my_progress | AC4 访客无 my_progress | passed | 0.046 |
| SQLite | test_ac4_progress.py | test_ac4_guest_with_cursor_still_no_progress | AC4 访客无 my_progress | passed | 0.053 |
| SQLite | test_ac4_progress.py | test_ac4_guest_cache_does_not_leak_progress | AC4 访客无 my_progress | passed | 0.058 |
| SQLite | test_ac4_progress.py | test_ac4_authenticated_returns_progress_key_on_every_item | AC4 访客无 my_progress | passed | 0.093 |
| SQLite | test_ac4_progress.py | test_ac4_progress_is_batched_not_n_plus_one | AC4 访客无 my_progress | passed | 0.092 |
| SQLite | test_ac4_progress.py | test_ac4_unauthorized_token_rejected | AC4 访客无 my_progress | passed | 0.037 |
| SQLite | test_contract_whitelist.py | test_contract_episode_field_set_is_exactly_the_whitelist | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.046 |
| SQLite | test_contract_whitelist.py | test_contract_guest_keys_and_no_contact_info | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.056 |
| SQLite | test_contract_whitelist.py | test_contract_summary_and_internal_fields_not_exposed | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.056 |
| SQLite | test_contract_whitelist.py | test_contract_guests_capped_at_two | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.133 |
| SQLite | test_contract_whitelist.py | test_contract_sponsored_episode_carries_disclosure | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.047 |
| SQLite | test_contract_whitelist.py | test_contract_limit_default_and_cap | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.069 |
| SQLite | test_contract_whitelist.py | test_contract_invalid_cursor_returns_422 | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.038 |
| SQLite | test_contract_whitelist.py | test_contract_tampered_cursor_rejected | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.032 |
| SQLite | test_contract_whitelist.py | test_contract_columns_only_enabled | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.050 |
| SQLite | test_contract_whitelist.py | test_contract_openapi_documents_both_endpoints | 契约：字段白名单 / limit 边界 / 游标校验 | passed | 0.046 |

合计 60 条，失败 0 条。
