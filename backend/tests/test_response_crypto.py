import base64
import unittest

from cryptography.exceptions import InvalidTag

from backend.app import create_app
from backend.response_crypto import response_link, seal, unseal


class ResponseEncryptionTests(unittest.TestCase):
    def app(self, byte):
        return create_app({
            "SECRET_KEY": "test-session-key",
            "TESTING": True,
            "SUBMISSION_DATA_KEY": base64.urlsafe_b64encode(bytes([byte]) * 32).decode("ascii").rstrip("="),
        })

    def test_ciphertext_requires_correct_key_and_type(self):
        comment = "Confidential feedback"
        with self.app(1).app_context():
            ciphertext = seal("comment", comment)
            self.assertNotIn(comment, ciphertext)
            self.assertNotEqual(ciphertext, seal("comment", comment))
            self.assertEqual(unseal("comment", ciphertext), comment)
            with self.assertRaises(InvalidTag):
                unseal("answer", ciphertext)
            original_link = response_link("token")

        with self.app(2).app_context():
            with self.assertRaises(InvalidTag):
                unseal("comment", ciphertext)
            self.assertNotEqual(response_link("token"), original_link)
