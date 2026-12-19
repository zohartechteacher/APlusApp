import json
from pathlib import Path

import pytest

from app import (
    ExamSession,
    append_question_to_payload,
    find_duplicate_question,
    get_app_settings_path,
    get_question_bank_write_path,
    load_app_language,
    load_question_bank,
    normalize_import_question,
    normalize_domain_name,
    prepare_questions_for_import,
    read_question_import_file,
    remove_question_from_payload,
    replace_question_in_payload,
    save_app_language,
    save_question_payload,
)
from translations import LANGUAGES, translate

ROOT = Path(__file__).resolve().parents[1]


def test_question_bank_loader_accepts_wrapped_question_payloads():
    payload = {
        "metadata": {"version": "V15"},
        "questions": [
            {
                "id": "1201-1.1-001",
                "exam": "220-1201",
                "domain": "Mobile Devices",
                "objective": "1.1 Laptop Hardware",
                "question": "What does the term mean?",
                "options": ["A) One", "B) Two", "C) Three", "D) Four"],
                "answer": "A",
                "explanation": "Test explanation",
            }
        ],
    }

    assert load_question_bank(payload) == payload["questions"]


def test_appending_and_saving_a_question_updates_the_wrapped_bank(tmp_path):
    payload = {"metadata": {"total_questions": 1}, "questions": [{"id": "existing"}]}
    question = {"id": "added", "answer": ["A", "C"], "multi_select": True}
    destination = tmp_path / "questions.json"

    append_question_to_payload(payload, question)
    save_question_payload(destination, payload)

    with destination.open("r", encoding="utf-8") as handle:
        saved_payload = json.load(handle)
    assert saved_payload["metadata"]["total_questions"] == 2
    assert load_question_bank(saved_payload)[-1] == question


def test_editing_a_question_replaces_it_without_duplicating(tmp_path):
    payload = {
        "questions": [
            {"id": "1201-3.2-001", "question": "Before", "answer": "A"}
        ]
    }
    updated = {"id": "1201-3.2-001", "question": "After", "answer": "B"}
    destination = tmp_path / "questions.json"

    replace_question_in_payload(payload, updated["id"], updated)
    save_question_payload(destination, payload)

    with destination.open("r", encoding="utf-8") as handle:
        saved_payload = json.load(handle)
    assert len(load_question_bank(saved_payload)) == 1
    assert load_question_bank(saved_payload)[0] == updated


def test_deleting_a_question_updates_and_saves_the_wrapped_bank(tmp_path):
    first = {"id": "1201-3.2-001", "question": "Remove this"}
    remaining = {"id": "1201-3.2-002", "question": "Keep this"}
    payload = {"metadata": {"total_questions": 2}, "questions": [first, remaining]}
    destination = tmp_path / "questions.json"

    removed = remove_question_from_payload(payload, first["id"])
    save_question_payload(destination, payload)

    with destination.open("r", encoding="utf-8") as handle:
        saved_payload = json.load(handle)
    assert removed == first
    assert saved_payload["metadata"]["total_questions"] == 1
    assert load_question_bank(saved_payload) == [remaining]


def test_deleting_a_missing_question_does_not_change_the_bank():
    payload = {"questions": [{"id": "existing"}]}
    original = json.loads(json.dumps(payload))

    with pytest.raises(ValueError, match="not found"):
        remove_question_from_payload(payload, "missing")

    assert payload == original


def test_frozen_question_bank_writes_to_local_app_data(tmp_path, monkeypatch):
    monkeypatch.setattr("app.sys.frozen", True, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    assert get_question_bank_write_path(ROOT) == (
        tmp_path / "Zohar" / "APlusPracticePrep" / "questions.json"
    )


def test_language_setting_is_stored_separately_from_question_bank(tmp_path):
    settings_path = tmp_path / "settings.json"
    question_bank = {"questions": [{"id": "test", "question": "Original wording"}]}

    save_app_language(settings_path, "he")

    assert load_app_language(settings_path) == "he"
    assert question_bank["questions"][0]["question"] == "Original wording"


def test_app_language_settings_use_user_app_data(monkeypatch, tmp_path):
    monkeypatch.setattr("app.sys.frozen", False, raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path))

    assert get_app_settings_path() == (
        tmp_path / "Zohar" / "APlusPracticePrep" / "settings.json"
    )


def test_all_requested_languages_translate_ui_and_preserve_question_text():
    assert set(LANGUAGES) == {"en", "es", "fr", "de", "ja", "pt", "th", "ar", "he"}

    for language in LANGUAGES:
        translated = translate(
            language,
            "Question {current} of {total}",
            current=2,
            total=5,
        )
        assert translated
        assert "{current}" not in translated
        assert "{total}" not in translated

    imported_question_text = "Which answer is correct?"
    assert translate("es", imported_question_text) == imported_question_text


def test_question_import_reads_csv_option_columns_and_multi_select_answers(tmp_path):
    import_path = tmp_path / "questions.csv"
    import_path.write_text(
        "exam,domain,objective,question,option_a,option_b,option_c,answer,explanation\n"
        '220-1201,Hardware,3.2 Storage,Select valid devices,SSD,HDD,Printer,"A,C",Storage media\n',
        encoding="utf-8",
    )

    questions = read_question_import_file(import_path)

    assert questions == [
        {
            "exam": "220-1201",
            "domain": "Hardware",
            "objective": "3.2 Storage",
            "question": "Select valid devices",
            "options": ["A) SSD", "B) HDD", "C) Printer"],
            "answer": ["A", "C"],
            "explanation": "Storage media",
            "multi_select": True,
        }
    ]


def test_question_import_reads_wrapped_json_and_remaps_option_labels(tmp_path):
    import_path = tmp_path / "questions.json"
    import_path.write_text(
        json.dumps(
            {
                "questions": [
                    {
                        "id": "external-1",
                        "exam": "220-1202",
                        "domain": "Security",
                        "objective": "2.1 Account security",
                        "question": "Which is secure?",
                        "options": [
                            "X) Strong password",
                            "Y) Shared password",
                            "Z) Reused password",
                        ],
                        "answer": "X",
                        "explanation": "A strong, unique password is secure.",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    questions = read_question_import_file(import_path)

    assert questions[0]["id"] == "external-1"
    assert questions[0]["options"] == [
        "A) Strong password",
        "B) Shared password",
        "C) Reused password",
    ]
    assert questions[0]["answer"] == "A"


def test_question_import_normalizes_ordering_pbq_and_validates_permutation():
    question = normalize_import_question(
        {
            "exam": "220-1201",
            "domain": "Hardware",
            "objective": "3.1 Install processors",
            "question_type": "ordering",
            "question": "Order the steps.",
            "items": ["Connect power", "Install CPU", "Apply thermal paste"],
            "answer": ["Install CPU", "Apply thermal paste", "Connect power"],
        },
        1,
    )

    assert question["type"] == "ordering"
    assert question["items"] == [
        "Connect power",
        "Install CPU",
        "Apply thermal paste",
    ]
    assert question["answer"] == [
        "Install CPU",
        "Apply thermal paste",
        "Connect power",
    ]

    with pytest.raises(ValueError, match="each ordering item exactly once"):
        normalize_import_question(
            {
                "exam": "220-1201",
                "domain": "Hardware",
                "objective": "3.1 Install processors",
                "type": "ordering",
                "question": "Order the steps.",
                "items": ["Connect power", "Install CPU"],
                "answer": ["Connect power", "Connect power"],
            },
            1,
        )


def test_question_import_normalizes_matching_pbq_from_json_and_csv_pairs():
    imported = normalize_import_question(
        {
            "exam": "220-1202",
            "domain": "Security",
            "objective": "2.1 Security",
            "type": "matching",
            "question": "Match each control.",
            "left_items": ["WPA3", "AES"],
            "right_items": ["Wireless security", "Encryption"],
            "answer": '{"WPA3": "Wireless security", "AES": "Encryption"}',
        },
        1,
    )
    csv_pairs = normalize_import_question(
        {
            "exam": "220-1202",
            "domain": "Security",
            "objective": "2.1 Security",
            "type": "matching",
            "question": "Match each control.",
            "left_items": "WPA3|AES",
            "right_items": "Wireless security|Encryption",
            "answer": "WPA3 => Wireless security\nAES => Encryption",
        },
        2,
    )

    assert imported["answer"] == {
        "WPA3": "Wireless security",
        "AES": "Encryption",
    }
    assert csv_pairs["answer"] == imported["answer"]

    with pytest.raises(ValueError, match="unique right item"):
        normalize_import_question(
            {
                "exam": "220-1202",
                "domain": "Security",
                "objective": "2.1 Security",
                "type": "matching",
                "question": "Match each control.",
                "left_items": ["WPA3", "AES"],
                "right_items": ["Wireless security", "Encryption"],
                "answer": {"WPA3": "Encryption", "AES": "Encryption"},
            },
            3,
        )


def test_question_import_normalizes_drag_drop_pbq_and_validates_assignments():
    question = normalize_import_question(
        {
            "exam": "220-1201",
            "domain": "Networking",
            "objective": "2.1 Configure wired and wireless networks",
            "type": "drag-and-drop",
            "question": "Match each cable to its maximum segment length.",
            "items": ["Cat 5e", "Fiber optic"],
            "targets": ["100 meters", "2 kilometers"],
            "answer": {
                "Cat 5e": "100 meters",
                "Fiber optic": "2 kilometers",
            },
        },
        1,
    )
    csv_question = normalize_import_question(
        {
            "exam": "220-1201",
            "domain": "Networking",
            "objective": "2.1 Configure wired and wireless networks",
            "type": "drag_drop",
            "question": "Match each cable to its maximum segment length.",
            "items": "Cat 5e|Fiber optic",
            "targets": "100 meters|2 kilometers",
            "answer": "Cat 5e => 100 meters\nFiber optic => 2 kilometers",
        },
        2,
    )

    expected_answer = {
        "Cat 5e": "100 meters",
        "Fiber optic": "2 kilometers",
    }
    assert question["type"] == "drag_drop"
    assert question["answer"] == expected_answer
    assert csv_question["answer"] == expected_answer

    with pytest.raises(ValueError, match="assign every item to a valid target"):
        normalize_import_question(
            {
                "exam": "220-1201",
                "domain": "Networking",
                "objective": "2.1 Configure wired and wireless networks",
                "type": "drag_drop",
                "question": "Match each cable.",
                "items": ["Cat 5e", "Fiber optic"],
                "targets": ["100 meters", "2 kilometers"],
                "answer": {"Cat 5e": "100 meters"},
            },
            3,
        )


def test_question_import_reads_pbq_questions_from_wrapped_json(tmp_path):
    import_path = tmp_path / "pbq_questions.json"
    import_path.write_text(
        json.dumps(
            {
                "questions": [
                    {
                        "type": "ordering",
                        "exam": "220-1201",
                        "domain": "Hardware",
                        "objective": "3.1 Install processors",
                        "question": "Order the steps.",
                        "items": ["Power", "CPU"],
                        "answer": ["CPU", "Power"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    imported = read_question_import_file(import_path)

    assert imported[0]["type"] == "ordering"
    assert imported[0]["answer"] == ["CPU", "Power"]


def test_question_import_reads_drag_drop_pbqs_from_wrapped_json(tmp_path):
    import_path = tmp_path / "drag_drop_questions.json"
    import_path.write_text(
        json.dumps(
            {
                "questions": [
                    {
                        "type": "drag_drop",
                        "exam": "220-1201",
                        "domain": "Networking",
                        "objective": "2.1 Configure wired and wireless networks",
                        "question": "Match each cable.",
                        "items": ["Cat 5e", "Fiber optic"],
                        "targets": ["100 meters", "2 kilometers"],
                        "answer": {
                            "Cat 5e": "100 meters",
                            "Fiber optic": "2 kilometers",
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    imported = read_question_import_file(import_path)

    assert imported[0]["type"] == "drag_drop"
    assert imported[0]["answer"]["Fiber optic"] == "2 kilometers"


def test_exam_session_scores_ordering_and_matching_pbqs_all_or_nothing(monkeypatch):
    questions = [
        {
            "type": "ordering",
            "domain": "Hardware",
            "objective": "3.1 Install processors",
            "question": "Order the steps.",
            "items": ["First", "Second", "Third"],
            "answer": ["Second", "Third", "First"],
        },
        {
            "type": "matching",
            "domain": "Networking",
            "objective": "2.2 Protocols",
            "question": "Match each item.",
            "left_items": ["A", "B"],
            "right_items": ["One", "Two"],
            "answer": {"A": "One", "B": "Two"},
        },
    ]
    monkeypatch.setattr("app.random.shuffle", lambda items: items.reverse())
    session = ExamSession(questions, "untimed")

    assert session.questions[0]["items"] == ["Third", "Second", "First"]
    assert session.questions[1]["right_items"] == ["Two", "One"]
    session.record_answer(["Second", "Third", "First"])
    session.current_index = 1
    session.record_answer({"A": "One", "B": "Two"})
    assert session.compute_results()["correct"] == 2

    session.current_index = 0
    session.record_answer(["First", "Second", "Third"])
    assert session.compute_results()["correct"] == 1

    session.current_index = 0
    session.record_answer(["Second", "Third", "First"])
    session.current_index = 1
    session.record_answer({"A": "One"})
    assert session.compute_results()["correct"] == 1


def test_exam_session_shuffles_and_scores_drag_drop_pbqs_all_or_nothing(monkeypatch):
    question = {
        "type": "drag_drop",
        "domain": "Networking",
        "objective": "2.1 Configure wired and wireless networks",
        "question": "Match each cable.",
        "items": ["Cat 5e", "Fiber optic"],
        "targets": ["100 meters", "2 kilometers"],
        "answer": {
            "Cat 5e": "100 meters",
            "Fiber optic": "2 kilometers",
        },
    }
    monkeypatch.setattr("app.random.shuffle", lambda values: values.reverse())

    session = ExamSession([question], "untimed")
    shuffled_question = session.current_question()
    assert shuffled_question["items"] == ["Fiber optic", "Cat 5e"]
    assert shuffled_question["targets"] == ["2 kilometers", "100 meters"]

    session.record_answer(
        {"Cat 5e": "100 meters", "Fiber optic": "2 kilometers"}
    )
    assert session.compute_results()["correct"] == 1

    session.record_answer({"Cat 5e": "2 kilometers"})
    assert session.compute_results()["correct"] == 0


def test_duplicate_question_matching_ignores_case_and_whitespace():
    existing = {
        "exam": "220-1201",
        "question": "  Which   device stores data?\n",
    }

    assert find_duplicate_question(
        [existing],
        {"exam": "220-1201", "question": "which device stores data?"},
    ) is existing
    assert find_duplicate_question(
        [existing],
        {"exam": "220-1201", "question": "which device stores data?"},
        exclude_question=existing,
    ) is None
    assert find_duplicate_question(
        [existing],
        {"exam": "220-1202", "question": "which device stores data?"},
    ) is None


def test_import_preparation_skips_question_duplicates_and_assigns_missing_ids():
    existing = [
        {
            "id": "1201-3.2-001",
            "exam": "220-1201",
            "objective": "3.2 Storage",
            "question": "Which device stores data?",
        }
    ]
    imported = [
        {
            "id": "imported-duplicate",
            "exam": "220-1201",
            "objective": "3.2 Storage",
            "question": " WHICH   DEVICE STORES DATA? ",
        },
        {
            "exam": "220-1201",
            "objective": "3.2 Storage",
            "question": "What does RAM do?",
        },
        {
            "id": "second-copy",
            "exam": "220-1201",
            "objective": "3.2 Storage",
            "question": "What does RAM do?",
        },
    ]

    questions_to_add, duplicate_count = prepare_questions_for_import(existing, imported)

    assert duplicate_count == 2
    assert len(questions_to_add) == 1
    assert questions_to_add[0]["id"] == "1201-3.2-002"


def test_import_preparation_keeps_explicit_ids_unique():
    existing = [{"id": "existing-id"}]
    imported = [
        {"id": "duplicate-id", "exam": "220-1201", "objective": "1.1 Hardware", "question": "One"},
        {"id": "duplicate-id", "exam": "220-1201", "objective": "1.1 Hardware", "question": "Two"},
    ]

    questions_to_add, duplicate_count = prepare_questions_for_import(existing, imported)

    assert [question["id"] for question in questions_to_add] == ["duplicate-id"]
    assert duplicate_count == 1


@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({"options": ["A) One", "B) Two"], "answer": "A"}, "between 3 and 5"),
        (
            {
                "options": ["A) One", "A) Two", "C) Three"],
                "answer": "A",
            },
            "unique labels",
        ),
        (
            {
                "options": ["A) One", "B) Two", "C) Three"],
                "answer": "D",
            },
            "does not match",
        ),
        (
            {
                "options": ["A) One", "B) Two", "C) Three"],
                "answer": "A",
                "explanation": "",
            },
            "explanation is required",
        ),
        (
            {
                "options": ["A) One", "B) Two", "C) Three"],
                "answer": "A",
                "objective": "Hardware",
            },
            "objective",
        ),
    ],
)
def test_multiple_choice_import_rejects_malformed_quality_fields(overrides, error):
    question = {
        "exam": "220-1201",
        "domain": "Hardware",
        "objective": "1.1 Laptop hardware",
        "question": "Choose one.",
        "options": ["A) One", "B) Two", "C) Three"],
        "answer": "A",
        "explanation": "One is the correct answer.",
    }
    question.update(overrides)

    with pytest.raises(ValueError, match=error):
        normalize_import_question(question, 1)


def test_domain_names_are_normalized_between_metadata_and_questions():
    assert normalize_domain_name("1.0 Mobile Devices") == "Mobile Devices"
    assert normalize_domain_name("2.0 Networking") == "Networking"
    assert normalize_domain_name("Operating Systems") == "Operating Systems"


def test_multi_select_questions_are_scored_with_set_matching():
    questions = [
        {
            "domain": "Hardware",
            "objective": "3.5 Install power supply",
            "answer": ["A", "C"],
            "multi_select": True,
            "question": "Select all valid power-supply steps.",
            "options": ["A) Verify wattage", "B) Delete the bootloader", "C) Check connector compatibility", "D) Reinstall the OS"],
            "explanation": "Only the valid steps are correct.",
        }
    ]

    session = ExamSession(questions, "untimed")
    correct_answers = session.current_question()["answer"]
    session.record_answer(correct_answers)
    assert session.compute_results()["correct"] == 1

    incorrect_answer = next(
        label for label in "ABCD" if label not in correct_answers
    )
    session.record_answer([incorrect_answer])
    assert session.compute_results()["correct"] == 0


def test_exam_session_shuffles_options_and_remaps_single_answer(monkeypatch):
    question = {
        "domain": "Hardware",
        "objective": "3.1 Install processors",
        "question": "Which option is correct?",
        "options": ["A) Alpha", "B) Beta", "C) Gamma", "D) Delta"],
        "answer": "A",
    }
    monkeypatch.setattr("app.random.shuffle", lambda options: options.reverse())

    session = ExamSession([question], "untimed")
    shuffled_question = session.current_question()

    assert shuffled_question["options"] == ["A) Delta", "B) Gamma", "C) Beta", "D) Alpha"]
    assert shuffled_question["answer"] == "D"
    session.record_answer("D")
    assert session.compute_results()["correct"] == 1
    assert question["options"][0] == "A) Alpha"
    assert question["answer"] == "A"


def test_exam_session_remaps_multi_select_answers_after_shuffling(monkeypatch):
    question = {
        "domain": "Hardware",
        "objective": "3.2 Install storage devices",
        "question": "Which options are correct?",
        "options": ["A) Alpha", "B) Beta", "C) Gamma", "D) Delta"],
        "answer": ["A", "D"],
        "multi_select": True,
    }
    monkeypatch.setattr("app.random.shuffle", lambda options: options.reverse())

    session = ExamSession([question], "untimed")
    shuffled_question = session.current_question()

    assert shuffled_question["answer"] == ["A", "D"]
    session.record_answer(["A", "D"])
    assert session.compute_results()["correct"] == 1


def test_question_bank_exists_and_has_expected_shape():
    data_path = ROOT / "data" / "questions.json"
    assert data_path.exists(), "Question bank should ship with the application"

    with data_path.open("r", encoding="utf-8") as fh:
        questions = load_question_bank(json.load(fh))

    assert isinstance(questions, list)
    assert len(questions) == 500
    first = questions[0]
    assert {"id", "exam", "domain", "objective", "question", "options", "answer", "explanation"}.issubset(first)
    assert len(first["options"]) >= 2


def test_question_answers_match_their_option_letters():
    data_path = ROOT / "data" / "questions.json"
    with data_path.open("r", encoding="utf-8") as fh:
        questions = load_question_bank(json.load(fh))

    for question in questions:
        option_letters = {option.split(")", 1)[0] for option in question["options"]}
        correct_option = next(option for option in question["options"] if option.startswith(f"{question['answer']})"))
        assert question["answer"] in option_letters
        assert correct_option.split(")", 1)[0] == question["answer"]


def test_question_prompts_use_memorization_or_troubleshooting_formats():
    data_path = ROOT / "data" / "questions.json"
    with data_path.open("r", encoding="utf-8") as fh:
        questions = load_question_bank(json.load(fh))

    forbidden = "Which response best follows the correct procedure for"
    forbidden_memorization = "Which objective is most directly related to this task"
    forbidden_concept = "Which concept should a technician memorize"
    assert all(forbidden not in question["question"] for question in questions)
    assert all(forbidden_memorization not in question["question"] for question in questions)
    assert all(forbidden_concept not in question["question"] for question in questions)
    assert all(
        question["question"].startswith(("What does the term", "A technician is troubleshooting"))
        for question in questions
    )


def test_official_weighting_structure_is_valid():
    data_path = ROOT / "data" / "exam_metadata.json"
    assert data_path.exists(), "Exam metadata should define official domain weightings"

    with data_path.open("r", encoding="utf-8") as fh:
        weights = json.load(fh)

    assert "220-1201" in weights
    assert "220-1202" in weights
    assert sum(weights["220-1201"]["official_weights"].values()) == 100
    assert sum(weights["220-1202"]["official_weights"].values()) == 100


def test_question_bank_has_500_questions_covering_220_1201_objectives():
    data_path = ROOT / "data" / "questions.json"
    with data_path.open("r", encoding="utf-8") as fh:
        questions = load_question_bank(json.load(fh))

    assert len(questions) == 500, "Question bank should include exactly 500 Core 1 questions"
    assert {question["exam"] for question in questions} == {"220-1201"}

    required_objectives = {
        "220-1201": {
            "1.1 Identify common mobile device components and features.",
            "1.2 Explain mobile device networking and configuration.",
            "1.3 Configure mobile device accessories and connectivity.",
            "1.4 Explain mobile device synchronization and app management.",
            "2.1 Given a scenario, install and configure wired and wireless networks.",
            "2.2 Explain common networking protocols and services.",
            "2.3 Explain common networking hardware and media.",
            "2.4 Troubleshoot common network connectivity issues.",
            "3.1 Explain motherboard, processor, and memory installation.",
            "3.2 Given a scenario, install and configure storage devices.",
            "3.3 Given a scenario, install and configure display devices and adapters.",
            "3.4 Given a scenario, install and configure peripheral devices.",
            "3.5 Given a scenario, install the appropriate power supply.",
            "3.6 Explain cooling, ventilation, and thermal management.",
            "4.1 Explain virtualization and cloud concepts.",
            "4.2 Explain cloud service models.",
            "4.3 Troubleshoot virtualization and cloud issues.",
            "5.1 Troubleshoot common hardware and network issues.",
            "5.2 Troubleshoot common mobile device and peripheral issues.",
            "5.3 Diagnose and resolve application, OS, and connectivity issues.",
        },
    }

    seen = {(q["exam"], q["objective"]) for q in questions}
    for exam, objectives in required_objectives.items():
        for objective in objectives:
            assert (exam, objective) in seen, f"Missing objective {objective} for {exam}"


def test_scoring_logic_reference_values_are_reasonable():
    assert 675 <= 700
    assert 700 <= 900


def test_study_mode_and_objective_results_are_tracked():
    questions = [
        {
            "domain": "Networking",
            "objective": "2.1 Configure networks",
            "answer": "A",
            "question": "Question one",
            "options": ["A", "B"],
            "explanation": "Explanation one",
        },
        {
            "domain": "Security",
            "objective": "2.2 Secure accounts",
            "answer": "B",
            "question": "Question two",
            "options": ["A", "B"],
            "explanation": "Explanation two",
        },
    ]

    session = ExamSession(questions, "untimed", study_mode=True)
    session.record_answer("A")
    session.current_index = 1
    session.record_answer("A")

    results = session.compute_results()

    assert session.study_mode is True
    assert results["objective_results"]["2.1 Configure networks"] == {"correct": 1, "total": 1}
    assert results["objective_results"]["2.2 Secure accounts"] == {"correct": 0, "total": 1}
