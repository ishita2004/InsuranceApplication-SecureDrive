"""TS-DOC-011 — storage backends: key validation, local disk and Azure Blob (BR-DOC-005, BR-DOC-012)."""

import pytest
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError, ServiceRequestError

from document_service.config import Settings
from document_service.storage import AzureBlobStorage, LocalStorage, build_storage, validate_key
from insurance_shared.config import ConfigurationError
from insurance_shared.errors import DomainError, NotFoundError, UpstreamServiceError

KEY = "0b7e6a2c-claim/4f1d9c3e-doc.pdf"


class FakeDownload:
    def __init__(self, data: bytes) -> None:
        self.data = data

    def readall(self) -> bytes:
        return self.data


class FakeContainer:
    """Duck-types the azure.storage.blob.ContainerClient methods the backend uses."""

    container_name = "claim-documents"

    def __init__(self, fail: Exception | None = None) -> None:
        self.blobs: dict[str, tuple[bytes, object]] = {}
        self.fail = fail
        self.created = 0

    def create_container(self) -> None:
        self.created += 1
        if self.created > 1:
            raise ResourceExistsError("exists")

    def upload_blob(self, name, data, overwrite, content_settings):
        if self.fail:
            raise self.fail
        if name in self.blobs and not overwrite:
            raise ResourceExistsError("blob exists")
        self.blobs[name] = (data, content_settings)

    def download_blob(self, name):
        if self.fail:
            raise self.fail
        if name not in self.blobs:
            raise ResourceNotFoundError("missing")
        return FakeDownload(self.blobs[name][0])


@pytest.mark.parametrize("key", [
    "../outside.pdf", "/etc/passwd.pdf", "claim/../../x.pdf", r"claim\doc.pdf", "claim/doc.exe", "claim/doc",
    "a/b/c.pdf", "claim/doc.pdf?x=1",
])
def test_invalid_keys_are_rejected(key):
    with pytest.raises(DomainError, match="Invalid storage key"):
        validate_key(key)


def test_local_round_trip_and_missing(tmp_path):
    storage = LocalStorage(tmp_path)
    storage.save(KEY, b"%PDF-1.4", "application/pdf")
    assert storage.load(KEY) == b"%PDF-1.4"
    with pytest.raises(NotFoundError):
        storage.load("0b7e6a2c-claim/missing.pdf")


def test_blob_round_trip_sets_content_type_and_attachment():
    container = FakeContainer()
    storage = AzureBlobStorage(container)
    storage.save(KEY, b"%PDF-1.4", "application/pdf")
    data, settings = container.blobs[KEY]
    assert data == b"%PDF-1.4"
    assert settings.content_type == "application/pdf" and settings.content_disposition == "attachment"
    assert storage.load(KEY) == b"%PDF-1.4"


def test_blob_never_overwrites():
    storage = AzureBlobStorage(FakeContainer())
    storage.save(KEY, b"one", "application/pdf")
    with pytest.raises(UpstreamServiceError):
        storage.save(KEY, b"two", "application/pdf")


def test_blob_missing_is_404_and_outage_is_503():
    with pytest.raises(NotFoundError) as missing:
        AzureBlobStorage(FakeContainer()).load(KEY)
    assert missing.value.code == "DOCUMENT_CONTENT_NOT_FOUND"
    down = AzureBlobStorage(FakeContainer(fail=ServiceRequestError("connection refused")))
    for call in (lambda: down.save(KEY, b"x", "application/pdf"), lambda: down.load(KEY)):
        with pytest.raises(UpstreamServiceError) as error:
            call()
        assert error.value.code == "STORAGE_UNAVAILABLE"


def test_blob_rejects_bad_keys_before_calling_azure():
    container = FakeContainer()
    with pytest.raises(DomainError):
        AzureBlobStorage(container).save("../x.pdf", b"x", "application/pdf")
    assert container.blobs == {}


def test_ensure_container_is_idempotent():
    container = FakeContainer()
    storage = AzureBlobStorage(container)
    storage.ensure_container()
    storage.ensure_container()
    assert container.created == 2


def test_settings_validation():
    with pytest.raises(ConfigurationError, match="STORAGE_BACKEND"):
        Settings(storage_backend="s3").validate()
    with pytest.raises(ConfigurationError, match="AZURE_STORAGE_ACCOUNT_URL"):
        Settings(storage_backend="azure_blob").validate()
    with pytest.raises(ConfigurationError, match="https"):
        Settings(storage_backend="azure_blob", azure_storage_account_url="http://acct.blob.core.windows.net").validate()
    Settings(storage_backend="azure_blob", azure_storage_account_url="https://acct.blob.core.windows.net").validate()


def test_build_storage_selects_backend(tmp_path):
    assert isinstance(build_storage(Settings(storage_root=str(tmp_path))), LocalStorage)
    azurite = ("DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;AccountKey="
               "Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;"
               "BlobEndpoint=http://127.0.0.1:10000/devstoreaccount1;")
    storage = build_storage(Settings(storage_backend="azure_blob", azure_storage_connection_string=azurite,
                                     azure_storage_container="docs"))
    assert isinstance(storage, AzureBlobStorage) and storage.container.container_name == "docs"
    entra = build_storage(Settings(storage_backend="azure_blob",
                                   azure_storage_account_url="https://acct.blob.core.windows.net"))
    assert entra.container.url.startswith("https://acct.blob.core.windows.net/claim-documents")
