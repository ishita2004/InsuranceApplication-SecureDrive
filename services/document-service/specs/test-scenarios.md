# document-service — Test Scenarios & Traceability

| TS | Scenario | AC | BR | Test |
|---|---|---|---|---|
| TS-DOC-001 | Magic-byte detection table | AC-DOC-002 | BR-DOC-003 | `unit/test_files.py::test_detect_content_type` |
| TS-DOC-002 | Filename sanitisation & path containment | AC-DOC-004 | BR-DOC-005 | `unit/test_files.py::test_sanitize_filename`, `::test_storage_rejects_escape` |
| TS-DOC-003 | PDF text extraction | AC-DOC-001 | BR-DOC-008 | `unit/test_files.py::test_extract_pdf_text` |
| TS-DOC-004 | Validation agent rule table | AC-DOC-008 | BR-DOC-008 | `unit/test_validation_agent.py` |
| TS-DOC-005 | Upload happy path + event | AC-DOC-001 | BR-DOC-010 | `integration/test_api.py::test_upload_fir_pdf` |
| TS-DOC-006 | Rejections (type, size, empty, duplicate, closed, foreign, limit) | AC-DOC-002…007 | BR-DOC-001…007 | `integration/test_api.py::test_upload_rejections` |
| TS-DOC-007 | Read access & download | AC-DOC-009…011 | BR-DOC-009 | `integration/test_api.py::test_read_access_and_download` |
| TS-DOC-008 | Cross-claim duplicate flag | — | BR-DOC-011 | `integration/test_api.py::test_cross_claim_duplicate_flagged` |
| TS-DOC-011 | Storage backends: key validation, local and Azure Blob round trip, no overwrite, 404/503 mapping, settings | AC-DOC-012, AC-DOC-013 | BR-DOC-005, BR-DOC-012 | `unit/test_storage.py` |
