import unittest

from mossstudio.model_discovery import HubDiscoveryError, HuggingFaceRepositoryClient


class FakeResponse:
    def __init__(self, payload, *, status_code=200, url="https://huggingface.co/api/models/owner/model"):
        self.payload = payload
        self.status_code = status_code
        self.url = url
        self.links = {}

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def close(self):
        return None


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.responses.pop(0)


class ModelDiscoveryTests(unittest.TestCase):
    def test_discovery_records_lfs_sha256_and_revision_pinned_git_blob_oid(self):
        blob_oid = "0123456789abcdef0123456789abcdef01234567"
        session = FakeSession(
            [
                FakeResponse({"sha": blob_oid, "gated": "auto"}),
                FakeResponse(
                    [
                        {
                            "type": "file",
                            "path": "config.json",
                            "size": 20,
                            "oid": blob_oid,
                        },
                        {
                            "type": "file",
                            "path": "transformer/model.safetensors",
                            "size": 40,
                            "lfs": {"oid": "sha256:" + "a" * 64},
                        },
                    ],
                    url=f"https://huggingface.co/api/models/owner/model/tree/{blob_oid}",
                ),
            ]
        )
        manifest = HuggingFaceRepositoryClient(session=session).discover("owner/model")
        self.assertEqual(manifest.files[0].git_oid, blob_oid)
        self.assertEqual(manifest.files[0].sha256, None)
        self.assertEqual(manifest.files[1].sha256, "a" * 64)
        self.assertIsNone(manifest.files[1].git_oid)

    def test_discovery_pins_revision_and_returns_selectable_files(self):
        session = FakeSession(
            [
                FakeResponse(
                    {
                        "sha": "0123456789abcdef0123456789abcdef01234567",
                        "gated": "manual",
                        "private": False,
                        "cardData": {"license": "other"},
                    }
                ),
                FakeResponse(
                    [
                        {
                            "type": "file",
                            "path": "transformer/model.safetensors",
                            "size": 1234,
                            "lfs": {"sha256": "a" * 64},
                        },
                        {"type": "file", "path": "../bad.gguf", "size": 1},
                        {"type": "file", "path": "README.md", "size": 100},
                    ],
                    url="https://huggingface.co/api/models/owner/model/tree/0123456789abcdef0123456789abcdef01234567",
                ),
            ]
        )
        manifest = HuggingFaceRepositoryClient(session=session).discover("owner/model", "release/v1", "read-token")
        self.assertEqual(manifest.resolved_revision, "0123456789abcdef0123456789abcdef01234567")
        self.assertTrue(manifest.requires_auth)
        self.assertTrue(manifest.requires_license)
        self.assertEqual(manifest.license, "other")
        self.assertEqual([item.path for item in manifest.files], ["transformer/model.safetensors"])
        self.assertEqual(manifest.files[0].size, 1234)
        self.assertEqual(manifest.files[0].sha256, "a" * 64)
        self.assertTrue(all(call[1]["headers"]["Authorization"] == "Bearer read-token" for call in session.calls))
        self.assertTrue(all(call[0].startswith("https://huggingface.co/") for call in session.calls))

    def test_access_denial_is_actionable_without_echoing_credentials(self):
        session = FakeSession([FakeResponse({}, status_code=403)])
        with self.assertRaisesRegex(HubDiscoveryError, "accept its terms") as raised:
            HuggingFaceRepositoryClient(session=session).discover("owner/model", token="secret")
        self.assertNotIn("secret", str(raised.exception))

    def test_repository_and_revision_are_validated_before_network_use(self):
        session = FakeSession([])
        client = HuggingFaceRepositoryClient(session=session)
        with self.assertRaises(ValueError):
            client.discover("../owner/model")
        with self.assertRaises(ValueError):
            client.discover("owner/model", "../revision")
        self.assertEqual(session.calls, [])


if __name__ == "__main__":
    unittest.main()
