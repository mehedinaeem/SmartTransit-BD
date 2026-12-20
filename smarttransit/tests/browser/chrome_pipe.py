"""Small optional Chrome DevTools driver using Python stdlib and local pipes."""
import json
import os
import select
import shutil
import subprocess
import tempfile
import time


class ChromePipe:
    def __enter__(self):
        chrome = shutil.which('google-chrome')
        if not chrome:
            raise RuntimeError('Google Chrome is required for this optional browser check.')
        self.profile = tempfile.TemporaryDirectory(prefix='smarttransit-chrome-')
        command_read, self.command_write = os.pipe()
        self.response_read, response_write = os.pipe()
        self.process = subprocess.Popen([
            'bash', '-c', f'exec 3<&{command_read} 4>&{response_write}; exec "$@"', 'chrome',
            chrome, '--headless', '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage',
            '--no-first-run', '--no-default-browser-check', '--remote-debugging-pipe',
            f'--user-data-dir={self.profile.name}',
        ], pass_fds=(command_read, response_write), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(command_read)
        os.close(response_write)
        self.buffer = b''
        self.sequence = 0
        return self

    def command(self, method, params=None, session=None):
        self.sequence += 1
        message = {'id': self.sequence, 'method': method, 'params': params or {}}
        if session:
            message['sessionId'] = session
        data = memoryview(json.dumps(message).encode() + b'\0')
        while data:
            written = os.write(self.command_write, data)
            data = data[written:]
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            while b'\0' in self.buffer:
                raw, self.buffer = self.buffer.split(b'\0', 1)
                response = json.loads(raw)
                if response.get('id') == self.sequence:
                    if 'error' in response:
                        raise RuntimeError(response['error'])
                    return response.get('result', {})
            if select.select([self.response_read], [], [], .2)[0]:
                chunk = os.read(self.response_read, 1024 * 1024)
                if not chunk:
                    raise RuntimeError('Chrome closed the DevTools pipe.')
                self.buffer += chunk
        raise TimeoutError(f'Chrome did not answer {method}.')

    def __exit__(self, *args):
        try:
            self.command('Browser.close')
        except (RuntimeError, TimeoutError, BrokenPipeError):
            self.process.terminate()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        os.close(self.command_write)
        os.close(self.response_read)
        self.profile.cleanup()
