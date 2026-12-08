import asyncio
import contextlib
import io
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from apps import server


class ForceTests(unittest.IsolatedAsyncioTestCase):
    async def test_sensor_and_status_use_newtons(self):
        class FakeSerial:
            in_waiting = 1

            def readline(self):
                server.shutdown_flag = True
                return b"25.00,-1.9613,-1.9000\n"

        with patch.multiple(server, ser=FakeSerial(), shutdown_flag=False,
                            latest_temperature=0.0, latest_force=0.0,
                            current_input_data=None):
            await server.sensor_task()
            status = await server.get_status()
            self.assertEqual(status["current_force"], -1.9)
            self.assertNotIn("current_pressure", status)

    async def test_contact_and_guarded_moves_use_force(self):
        class FakeSerial:
            is_open = True

            def reset_input_buffer(self):
                pass

            def write(self, data):
                if data == b"t\n":
                    server.latest_force = 0
                    server.serial_line_queue.put_nowait("# TARE_OK")

            def flush(self):
                pass

        async def sleep_with_drift(duration, phase_name="", check_interval=0.1):
            if phase_name == "Maintaining contact":
                server.latest_force = -8.826
            return False

        with tempfile.TemporaryDirectory() as directory:
            with patch.multiple(
                server, send_data_lock=asyncio.Lock(), current_input_lock=asyncio.Lock(),
                stepper_queue=asyncio.Queue(), serial_line_queue=asyncio.Queue(),
                ser=FakeSerial(), logs_dir=Path(directory), latest_temperature=20.0,
                latest_force=0.0, platform_force=0.0, current_input_data=None,
                skip_waiting_flag=False, sleep_with_skip=sleep_with_drift, create=True,
            ):
                data = server.InputData(
                    drawing_temperature=20, contact_temperature=20, contact_time=1,
                    drawing_force=9.80665, drawing_slowness=100, drawing_height=1,
                    curing_temperature=20, curing_intensity=0, curing_time=1,
                    stretching_delay=0,
                )
                commands = []

                async def process_commands():
                    guarded_moves = 0
                    while guarded_moves < 2:
                        command = await server.stepper_queue.get()
                        commands.append(command)
                        if command["command"] == "START":
                            server.latest_force = -1.95
                            command["result"].set_result(True)
                            await asyncio.sleep(0.2)
                            self.assertTrue(server.stepper_queue.empty())
                            server.latest_force = -1.97
                            continue
                        if command["command"] == "MOVE":
                            server.latest_force = -2.549729
                        elif command["command"] == "GUARDED_MOVE":
                            guarded_moves += 1
                            if guarded_moves == 1:
                                await server.update_param({"param": "drawing_force", "value": 11.76798})
                        if "result" in command:
                            command["result"].set_result(True)

                processor = asyncio.create_task(process_commands())
                await asyncio.wait_for(server.receive_data(data), timeout=5)
                await asyncio.wait_for(processor, timeout=5)

                moves = [c["force_threshold"] for c in commands if c["command"] == "GUARDED_MOVE"]
                updates = [c["value"] for c in commands if c["command"] == "SET_THRESHOLD"]
                self.assertAlmostEqual(moves[0], 12.356379)
                self.assertAlmostEqual(moves[1], 14.317709)
                self.assertAlmostEqual(updates[0], 14.317709)
                self.assertAlmostEqual(server.platform_force, 2.549729)
                log = next(Path(directory).glob("*.txt")).read_text()
                self.assertIn("Current Force:", log)
                self.assertNotIn("Current Pressure:", log)


class PlotForceTests(unittest.TestCase):
    def test_old_gram_and_new_newton_logs(self):
        try:
            import matplotlib
            import pandas
            import tkinter
            from tkinter import filedialog
        except ImportError as exc:
            self.skipTest(f"Plotting dependency unavailable: {exc}")

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "log.txt"
            log.write_text(
                "2026-01-01T00:00:00\tCurrent Temperature: 25\t"
                "Current Pressure: -200\tStatus: Drawing\n"
                "2026-01-01T00:00:01\tCurrent Temperature: 25\t"
                "Current Force: 1e-05\tStatus: Drawing\n"
            )
            with patch.object(tkinter, "Tk"), \
                 patch.object(filedialog, "askopenfilename", return_value=str(log)), \
                 patch.object(plt, "show"), \
                 contextlib.redirect_stdout(io.StringIO()):
                result = runpy.run_path(str(Path(__file__).parent / "logs" / "logplotter.py"))
            self.assertAlmostEqual(result["df"]["force"].iloc[0], -1.96133)
            self.assertAlmostEqual(result["df"]["force"].iloc[1], 0.00001)
            self.assertEqual(result["ax_force"].get_ylabel(), "Force (N)")
            plt.close(result["fig"])


if __name__ == "__main__":
    unittest.main()
