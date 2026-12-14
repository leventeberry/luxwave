"""Background hardware writer: keeps the UI smooth and coalesces rapid changes per device."""
import threading
import traceback


class Worker:
    def __init__(self, on_result=None):
        self.on_result = on_result or (lambda dev, err: None)
        self.pending = {}
        self.cond = threading.Condition()
        threading.Thread(target=self._run, daemon=True).start()

    def submit(self, device, fn):
        """fn(device) runs on the worker; a newer job for the same device replaces an older one."""
        with self.cond:
            self.pending[device.id] = (device, fn)
            self.cond.notify()

    def _run(self):
        while True:
            with self.cond:
                while not self.pending:
                    self.cond.wait()
                _, (device, fn) = self.pending.popitem()
            try:
                fn(device)
                self.on_result(device, None)
            except Exception as e:  # report to UI, keep going
                traceback.print_exc()
                self.on_result(device, str(e))
