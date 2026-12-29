import http.client
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path

from PIL import Image

from wristsmith import config, editor, options


class Server(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.folder = Path(self.temporary.name)
        self.server = editor.make_server(self.folder)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.temporary.cleanup()

    def ask(self, method, path, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, data

    def post(self, path, body, language="en"):
        body = body if isinstance(body, bytes) else json.dumps(body)
        status, data = self.ask("POST", path, body, **{"X-Wristsmith": "1", "X-Language": language})
        return status, json.loads(data)

    def test_pages_open(self):
        for path in ("/", "/web/editor.js", "/web/editor.css", "/fonts/rajdhani.ttf", "/api/start",
                     "/api/locale?language=ru", "/sample/hands/breguet", "/sample/background/vinyl",
                     "/sample/font/gothic", "/sample/finish/stars"):
            with self.subTest(path):
                self.assertEqual(self.ask("GET", path)[0], 200)

    def test_refuses_other_sites(self):
        self.assertEqual(self.ask("GET", "/api/start", Host="site.example")[0], 403)
        self.assertEqual(self.ask("POST", "/api/save", "{}")[0], 403)

    def test_does_not_hand_out_outside_files(self):
        for path in ("/web/../config.py", "/web/..%2fconfig.py", "/fonts/anton.LICENSE.txt"):
            self.assertEqual(self.ask("GET", path)[0], 404)
        self.assertEqual(self.ask("GET", "/api/open?file=/etc/passwd")[0], 422)

    def test_draws(self):
        status, data = self.post("/api/draw", options.defaults())
        self.assertEqual(status, 200)
        self.assertIn("frame_0", data["images"])

    def test_errors_become_messages_in_the_chosen_language(self):
        for language, word in (("en", "use 40 to 800"), ("pt-BR", "use de 40 a 800"), ("es", "usa de 40"), ("ru", "допустимо")):
            status, data = self.post("/api/draw", {"art": {"size": -1}}, language)
            self.assertEqual(status, 422)
            self.assertIn(word, data["error"])

    def test_upload_save_and_reopen(self):
        memory = io.BytesIO()
        Image.new("RGB", (50, 50), "red").save(memory, "PNG")
        status, data = self.post("/api/art?name=..%2F..%2Fmy%20art.png", memory.getvalue())
        self.assertEqual(status, 200)
        self.assertEqual(Path(data["file"]).parent, (self.folder / "art").resolve())
        cfg = options.check({"general": {"id": "test"}, "art": {"file": data["file"]}})
        self.assertEqual(self.post("/api/save", cfg)[0], 200)
        written = (self.folder / "test.toml").read_text("utf-8")
        self.assertIn('file = "art/my_art.png"', written)  # relative: reveals no folders of the computer
        self.assertEqual(config.load(self.folder / "test.toml")["art"], cfg["art"])

    def test_refuses_art_that_is_not_a_picture(self):
        self.assertEqual(self.post("/api/art?name=x.png", b"not at all")[0], 422)


if __name__ == "__main__":
    unittest.main()
