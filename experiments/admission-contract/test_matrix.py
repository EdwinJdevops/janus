import pathlib
import runpy
import unittest


class MatrixScheduleTests(unittest.TestCase):
    def test_reproducible_complete_position_balance(self):
        schedule = runpy.run_path(str(pathlib.Path(__file__).with_name('run-pulse-matrix.py')))['schedule']
        cases = schedule(20261221)
        self.assertEqual(cases, schedule(20261221))
        self.assertEqual(len(cases), 9)
        for treatment in ('fault-only', 'default', 'tuned'):
            selected = [row for row in cases if row['treatment'] == treatment]
            self.assertEqual({row['position'] for row in selected}, {1, 2, 3})
            self.assertEqual({row['repeat'] for row in selected}, {1, 2, 3})
