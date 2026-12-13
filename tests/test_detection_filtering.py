import argparse
import unittest

import detect_video


def detection(class_id, confidence, box):
    return {
        "class_id": class_id,
        "class": {
            1: "Car",
            2: "Person",
            5: "Electrical Pole",
            21: "Garbage on Public Place",
        }[class_id],
        "confidence": confidence,
        "x1": box[0],
        "y1": box[1],
        "x2": box[2],
        "y2": box[3],
    }


class ClassConfidenceParsingTests(unittest.TestCase):
    def test_default_class_confidence_thresholds(self):
        self.assertEqual(
            detect_video.DEFAULT_CLASS_CONF_THRESHOLDS,
            {"Garbage on Public Place": 0.28, "Tree": 0.20},
        )

    def test_parses_class_names_with_spaces(self):
        parsed = detect_video.parse_class_conf_overrides(
            "Garbage on Public Place=0.28, Tree=0.20"
        )

        self.assertEqual(
            parsed,
            {"Garbage on Public Place": 0.28, "Tree": 0.20},
        )

    def test_parser_accepts_threshold_overrides(self):
        args = detect_video.build_parser().parse_args([
            "--class-conf", "Person=0.10",
            "--dedupe-containment-threshold", "0.9",
            "--dedupe-iou-threshold", "0.7",
        ])

        self.assertEqual(args.class_conf, {"Person": 0.10})
        self.assertEqual(args.dedupe_containment_threshold, 0.9)
        self.assertEqual(args.dedupe_iou_threshold, 0.7)

    def test_rejects_invalid_or_duplicate_thresholds(self):
        for value in ("Person=1.1", "Person=-0.1", "Person=nope", "Person=0.2,Person=0.3"):
            with self.subTest(value=value):
                with self.assertRaises(argparse.ArgumentTypeError):
                    detect_video.parse_class_conf_overrides(value)

    def test_applies_defaults_and_command_line_overrides(self):
        detections = [
            detection(21, 0.27, (0, 0, 10, 10)),
            detection(21, 0.30, (20, 0, 30, 10)),
            detection(1, 0.16, (40, 0, 50, 10)),
            detection(1, 0.22, (60, 0, 70, 10)),
        ]
        overrides = detect_video.parse_class_conf_overrides("Car=0.20")

        kept, removed = detect_video.filter_detections_by_class_conf(
            detections, global_conf=0.15, class_conf=overrides
        )

        self.assertEqual(kept, [detections[1], detections[3]])
        self.assertEqual(removed, 2)


class DuplicateMergingTests(unittest.TestCase):
    def test_keeps_highest_confidence_box_when_one_is_contained(self):
        smaller = detection(5, 0.26, (20, 20, 40, 50))
        larger = detection(5, 0.89, (10, 10, 60, 70))

        kept, removed = detect_video.merge_duplicate_detections([smaller, larger])

        self.assertEqual(kept, [larger])
        self.assertEqual(removed, 1)

    def test_merges_high_iou_boxes_but_keeps_other_classes(self):
        first = detection(5, 0.7, (0, 0, 10, 10))
        overlapping = detection(5, 0.6, (1, 0, 11, 10))
        other_class = detection(2, 0.5, (1, 0, 11, 10))

        kept, removed = detect_video.merge_duplicate_detections(
            [overlapping, other_class, first]
        )

        self.assertEqual(removed, 1)
        self.assertEqual(kept, [other_class, first])

    def test_duplicate_thresholds_are_configurable(self):
        first = detection(5, 0.7, (0, 0, 10, 10))
        second = detection(5, 0.6, (1, 0, 11, 10))

        kept, removed = detect_video.merge_duplicate_detections(
            [first, second], containment_threshold=1.0, iou_threshold=1.0
        )

        self.assertEqual(kept, [first, second])
        self.assertEqual(removed, 0)


if __name__ == "__main__":
    unittest.main()
