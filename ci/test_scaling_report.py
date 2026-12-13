import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from xml.etree import ElementTree

import scaling_report as report


class ScalingReport(TestCase):
    """Synthetic parser inputs only. Never save these as live observations."""

    def put(self, name, data):
        (self.folder / name).write_text(json.dumps(data), encoding="utf-8")

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.dest = self.folder / "report"
        self.start = "2026-01-01T00:00:00Z"
        self.put("run.json", dict(name="cloudpixels-test", region="ap-south-1",
                                  commit="a" * 40, digest="sha256:" + "b" * 64,
                                  start=self.start, end="2026-01-01T00:05:00Z"))
        self.points = [dict(Timestamp="2026-01-01T00:02:00Z", Maximum=0.0),
                       dict(Timestamp=self.start, Maximum=6)]
        self.put("visible.json", dict(Label=report.METRICS[0], Datapoints=self.points))
        self.put("inflight.json", dict(Label=report.METRICS[1], Datapoints=[]))
        worker = "cloudpixels-test-worker"
        service = dict(serviceName=worker, desiredCount=2, runningCount=1, pendingCount=1,
                       clusterArn="arn:aws:ecs:ap-south-1:123456789012:cluster/" + worker)
        self.snapshot = dict(observed="2026-01-01T05:31:00+05:30", services=[service], failures=[])
        self.put("ecs.jsonl", self.snapshot)
        alarm = dict(AlarmName="cloudpixels-test-backlog", HistoryItemType="StateUpdate",
                     Timestamp=self.start, HistoryData=json.dumps({"newState": {"stateValue": "ALARM"}}))
        self.put("alarms.json", dict(AlarmHistoryItems=[alarm]))
        self.activity = dict(ResourceId=f"service/{worker}/{worker}", StatusCode="Failed",
                             ScalableDimension="ecs:service:DesiredCount", Cause="PRIVATE",
                             StartTime=self.start)
        self.put("activities.json", dict(ScalingActivities=[self.activity]))

    def test_redacted_chronology_and_gaps(self):
        report.main(self.folder, self.dest)
        with (self.dest / "timeline.csv").open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([row["visible"] for row in rows], ["6", "", "0"])
        self.assertEqual([row["inflight"] for row in rows], [""] * 3)
        self.assertEqual(rows[1]["utc"], "2026-01-01T00:01:00+00:00")
        self.assertEqual([rows[1][key] for key in report.FIELDS[2:]], ["2", "1", "1"])
        self.assertIn("backlog ALARM", rows[0]["events"])
        self.assertIn("Failed", rows[0]["events"])
        svg = (self.dest / "scaling.svg").read_text(encoding="utf-8")
        ElementTree.fromstring(svg)
        self.assertNotIn("PRIVATE", svg + str(rows))
        self.assertNotIn("123456789012", svg + str(rows))
        self.assertNotIn('stroke-width="2"', svg)
        with self.assertRaises(FileExistsError):
            report.main(self.folder, self.dest)

    def test_bad_metric_samples(self):
        for point in [self.points[0], dict(Timestamp="2026-01-01T00:01:00Z", Maximum=-1),
                      dict(Timestamp="2026-01-01T00:05:00Z", Maximum=1),
                      dict(Timestamp="2026-01-01T00:01:00", Maximum=1)]:
            with self.subTest(point=point), self.assertRaises(ValueError):
                self.put("visible.json", dict(Label=report.METRICS[0], Datapoints=self.points + [point]))
                report.main(self.folder, self.dest)
        self.assertFalse(self.dest.exists())

    def test_wrong_service(self):
        self.snapshot["services"][0]["serviceName"] = "other"
        self.put("ecs.jsonl", self.snapshot)
        with self.assertRaises(ValueError):
            report.read_capture(self.folder)

    def test_mixed_accounts(self):
        path = self.folder / "ecs.jsonl"
        first = path.read_text(encoding="utf-8")
        second = first.replace("123456789012", "234567890123").replace("05:31", "05:32")
        path.write_text(first + "\n" + second, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unexpected ECS"):
            report.read_capture(self.folder)

    def test_adjacent_samples_connect(self):
        self.points.append(dict(Timestamp="2026-01-01T00:01:00Z", Maximum=2))
        self.put("visible.json", dict(Label=report.METRICS[0], Datapoints=self.points))
        report.main(self.folder, self.dest)
        svg = (self.dest / "scaling.svg").read_text(encoding="utf-8")
        self.assertEqual(svg.count('stroke-width="2"'), 2)

    def test_wrong_target(self):
        self.activity["ResourceId"] = "service/other/other"
        self.put("activities.json", dict(ScalingActivities=[self.activity]))
        with self.assertRaises(ValueError):
            report.read_capture(self.folder)

    def test_unknown_is_not_idle(self):
        self.put("visible.json", dict(Label=report.METRICS[0], Datapoints=[]))
        self.put("alarms.json", dict(AlarmHistoryItems=[]))
        self.put("activities.json", dict(ScalingActivities=[]))
        report.main(self.folder, self.dest)
        svg = (self.dest / "scaling.svg").read_text(encoding="utf-8")
        self.assertIn("No matching events", svg)
        self.assertIn("visible (0)", svg)
        self.assertNotIn("idle OK", svg)
