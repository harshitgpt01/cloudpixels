"""Build a redacted UTC timeline from one private CloudPixels capture, offline."""

import argparse
import csv
import json
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

FIELDS = ("visible", "inflight", "desired", "running", "pending")
METRICS = ("ApproximateNumberOfMessagesVisible", "ApproximateNumberOfMessagesNotVisible")


def instant(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Timestamp requires a UTC offset")
    return result.astimezone(timezone.utc)


def count(value):
    if type(value) not in (float, int) or value < 0 or value != int(value):
        raise ValueError("Expected a nonnegative whole count")
    return int(value)


def read_capture(folder):
    def read(name):
        return json.loads((folder / name).read_text(encoding="utf-8-sig"))

    meta = read("run.json")
    name, commit, digest = meta["name"], meta["commit"], meta["digest"]
    if (meta["region"] != "ap-south-1" or not re.fullmatch(r"cloudpixels-[a-z0-9]{3,32}", name)
            or not re.fullmatch("[a-f0-9]{40}", commit)
            or not re.fullmatch("sha256:[a-f0-9]{64}", digest)):
        raise ValueError("Invalid run metadata")
    start, end = instant(meta["start"]), instant(meta["end"])
    if not timedelta(0) < end - start <= timedelta(hours=1):
        raise ValueError("Expected a capture of up to one hour")
    rows = defaultdict(dict)

    def sample(t, field, value):
        if not start <= t < end or field in rows[t]:
            raise ValueError("Duplicate or out-of-window observation")
        rows[t][field] = count(value)

    for field, label in zip(FIELDS[:2], METRICS, strict=True):
        data = read(field + ".json")
        if data["Label"] != label:
            raise ValueError("Wrong CloudWatch metric")
        for point in data["Datapoints"]:
            t = instant(point["Timestamp"])
            if t.second or t.microsecond:
                raise ValueError("Expected minute-aligned queue statistics")
            sample(t, field, point["Maximum"])

    worker = name + "-worker"
    cluster = None
    for line in (folder / "ecs.jsonl").read_text(encoding="utf-8-sig").splitlines():
        snapshot = json.loads(line)
        service, = snapshot["services"]
        if cluster is None:
            cluster = service["clusterArn"]
        if (snapshot["failures"] or service["serviceName"] != worker
                or service["clusterArn"] != cluster
                or not re.fullmatch(r"arn:aws:ecs:ap-south-1:[0-9]{12}:cluster/" + worker, cluster)):
            raise ValueError("Unexpected ECS service or lookup failure")
        for field in FIELDS[2:]:
            sample(instant(snapshot["observed"]), field, service[field + "Count"])
    if not rows or not any("running" in row for row in rows.values()):
        raise ValueError("Missing ECS observations")

    def event(t, label):
        if start <= t < end:
            rows[t].setdefault("events", []).append(label)

    for item in read("alarms.json")["AlarmHistoryItems"]:
        alarm = item["AlarmName"].removeprefix(name + "-")
        if item["AlarmName"] != name + "-" + alarm or alarm not in ("idle", "backlog", "dead-letters"):
            continue
        if item["HistoryItemType"] == "StateUpdate":
            state = json.loads(item["HistoryData"])["newState"]["stateValue"]
            if state not in ("OK", "ALARM", "INSUFFICIENT_DATA"):
                raise ValueError("Unknown alarm state")
            event(instant(item["Timestamp"]), alarm + " " + state)
    for item in read("activities.json")["ScalingActivities"]:
        if (item["ResourceId"] != f"service/{worker}/{worker}"
                or item["ScalableDimension"] != "ecs:service:DesiredCount"):
            raise ValueError("Unexpected scaling target")
        status = item["StatusCode"]
        if status not in ("Successful", "Failed", "Overridden", "Unfulfilled", "Pending", "InProgress"):
            raise ValueError("Unknown activity status")
        event(instant(item["StartTime"]), "Scaling started (" + status + ")")
    return start, end, commit, digest, dict(sorted(rows.items()))


def chart(start, end, commit, digest, rows):
    """Draw only observed samples. Never interpolate across a missing period."""
    def x(t):
        return round(90 + 940 * ((t - start) / (end - start)), 2)

    colors = ("#006059", "#bd5400", "#4338ac", "#007469", "#ab4b00")
    events = [(t, label) for t, row in rows.items() for label in row.get("events", [])]
    height = 640 + 21 * max(1, len(events))
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 {height}" font-family="sans-serif" fill="#162c41">',
           '<rect width="100%" height="100%" fill="white"/>']

    def label(a, b, value, size=14, color="#162c41"):
        out.append(f'<text x="{a}" y="{b}" font-size="{size}" fill="{color}">{value}</text>')

    label(40, 40, "CloudPixels   /   Scaling observations", 25)
    label(40, 68, f"Mumbai   ·   {start:%Y-%m-%d %H:%M:%S} – {end:%Y-%m-%d %H:%M:%S} UTC   ·   {commit[:12]}   ·   {digest[:19]}")
    label(40, 93, "Imported data • Gaps are unknown. Verify source records and manual interventions separately.")
    for i in range(6):
        t = start + (end - start) * (i / 5)
        label(x(t) - 28, 528, f"{t:%H:%M:%S}", 12)
    for top, title, fields, interval in ((150, "SQS   /   one-minute maxima", FIELDS[:2], 60),
                                          (360, "ECS   /   task counts", FIELDS[2:], 23)):
        label(40, top - 20, title, 18)
        peak = max((row[f] for row in rows.values() for f in fields if f in row), default=0)
        for value in sorted({0, max(1, peak) // 2, max(1, peak)}):
            y = top + 140 - 140 * value / max(1, peak)
            label(42, y + 5, value)
            out.append(f'<path d="M90 {y} H1030" stroke="#d5dfe6"/>')
        for j, field in enumerate(fields):
            color = colors[FIELDS.index(field)]
            points = [(t, row[field]) for t, row in rows.items() if field in row]
            label(575 + j * 155, top - 20, f"{field} ({len(points)})", 15, color)
            prev = None
            for t, value in points:
                a, b = x(t), top + 140 - 140 * value / max(1, peak)
                if prev and (t - prev[0]).total_seconds() <= interval:
                    out.append(f'<path d="M{prev[1]} {prev[2]} L{a} {b}" stroke="{color}" stroke-width="2"/>')
                out.append(f'<circle cx="{a}" cy="{b}" r="{5-j*1.5}" fill="{color}"><title>{t.isoformat()} {field} {value}</title></circle>')
                prev = t, a, b
    label(40, 572, "Alarm transitions and scaling activities   /   UTC", 18)
    if not events:
        label(40, 606, "No matching events recorded")
    for i, (t, message) in enumerate(events):
        out.append(f'<path d="M{x(t)} 150 v140 m0 70 v140" stroke="#62778a" stroke-dasharray="3 5"/>')
        label(40, 606 + i * 21, f"{t:%H:%M:%S}   ·   {message}")
    return "\n".join(out + ["</svg>"])


def main(folder, destination):
    capture = read_capture(folder)
    svg = chart(*capture)
    destination.mkdir(parents=True, exist_ok=False)
    with (destination / "timeline.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["utc", *FIELDS, "events"])
        for t, row in capture[-1].items():
            writer.writerow([t.isoformat(), *(row.get(f, "") for f in FIELDS),
                             " | ".join(row.get("events", []))])
    (destination / "scaling.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        main(args.capture, args.destination)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, OSError):
        parser.error("Check the capture schema and choose a new output directory.")
