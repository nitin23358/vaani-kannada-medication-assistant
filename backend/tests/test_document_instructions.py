from app.services.document_instructions import free_text_entries, read_table, scan_transcript


def cell(text,x,y):
    return {"text":text, "score":.95, "x":x, "y":y, "h":.015}


def test_sloped_table_separates_medicines_from_supply():
    header = ["Name of Medicine", "Frequency", "Duration", "Instruction", "Total Quantity"]
    rows = [header,["Example A","BID","5DAY","AfterMeal","11 TABLET"],
            ["Example B","HS","3DAY","Before Meal","4 CAPSULE"]]
    boxes = [cell(value,.1+c*.17,.35+r*.04-c*.002)
             for r,row in enumerate(rows) for c,value in enumerate(row)]
    boxes.extend([cell("Other Advice:",.1,.55),cell("Follow up in 3 days",.1,.59)])
    entries = read_table(list(reversed(boxes)))
    assert [e["medicine"] for e in entries] == ["Example A","Example B"]
    for entry in entries:
        assert entry["check_text"] is None
        assert entry["kannada"] is None
        assert entry["kannada_notes"]
        assert any("dose per administration" in s for s in entry["notes"])
        assert any(f["label"] == "Total quantity supplied" for f in entry["fields"])
        assert all(f["kannada"] for f in entry["fields"])
    assert entries[0]["kannada_summary"] == "ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ, 5 ದಿನಗಳವರೆಗೆ, ಊಟದ ನಂತರ."
    assert entries[1]["kannada_summary"] == "ಮಲಗುವ ಸಮಯದಲ್ಲಿ, 3 ದಿನಗಳವರೆಗೆ, ಊಟಕ್ಕೆ ಮೊದಲು."
    assert "11" not in entries[0]["kannada_summary"]
    spoken = scan_transcript(entries[0])
    assert spoken.index("ಪ್ರತಿ ಬಾರಿಯ ಪ್ರಮಾಣ ಸ್ಪಷ್ಟವಾಗಿಲ್ಲ") < spoken.index(entries[0]["kannada_summary"])
    assert "11" not in spoken


def test_free_text_preserves_wrapped_condition_and_other_medicine():
    entries = free_text_entries("Amoxicillin 500mg 1-0-1 PC for 5 days\nexcept on Monday\nAzithromycin 500mg OD AC x 3d")
    assert len(entries) == 2
    assert entries[0]["check_text"] is None and "Monday" in entries[0]["source"]
    assert entries[0]["kannada_notes"] and entries[0]["kannada_summary"] is None
    assert entries[1]["kannada"] and entries[1]["check_text"]


def test_dose_on_next_line_stays_with_product():
    first, second = free_text_entries("Amoxicillin 500mg\n1 tablet twice daily\nParacetamol 650mg TDS SOS")
    assert first["medicine"] == "Amoxicillin" and first["kannada"]
    assert first["source"].endswith("1 tablet twice daily")
    assert second["medicine"] == "Paracetamol"


def test_unknown_table_qualifier_stays_visible_and_blocks_speech():
    columns = ["Medicine","Dose","Frequency","Remarks"]
    row = ["Amoxicillin","1 tablet","BID","Hold until reviewed"]
    boxes = [cell(v,.1+i*.19,.2+j*.05) for j, values in enumerate([columns,row])
             for i,v in enumerate(values)]
    entry, = read_table(boxes)
    assert entry["fields"][-1]["source"] == row[-1]
    assert entry["check_text"] is None and entry["notes"]
    assert entry["kannada_summary"] == "ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ."
    assert entry["kannada_notes"]
    assert entry["kannada_summary"] not in scan_transcript(entry)



def test_whole_supply_gives_calculated_dose_and_checked_kannada():
    header = ["Name of Medicine", "Frequency", "Duration", "Instruction", "Total Quantity"]
    rows = [header, ["TAB SINAREST", "BID", "5DAY", "AfterMeal", "10 TABLET"],
            ["CIPMOX500MG", "BID", "5DAY", "AfterMeal", "10 CAPSULE"]]
    boxes = [cell(value, .1+c*.17, .35+r*.04) for r, row in enumerate(rows) for c, value in enumerate(row)]
    boxes[5]["score"] = .55   # hard-to-read print is advisory, not blocking
    entries = read_table(boxes)
    sinarest, cipmox = entries
    assert sinarest["check_text"] == "Take [Sinarest] 1 tablet Twice daily For 5 days After food"
    assert sinarest["kannada"].startswith("\u0cb8\u0cbf\u0ca8\u0cb0\u0cc6\u0cb8\u0ccd\u0c9f\u0ccd (Sinarest), 1 ")
    assert any(f["label"] == "Dose per administration (calculated)" for f in sinarest["fields"])
    assert any("difficult to read" in n for n in sinarest["notes"])
    assert cipmox["check_text"].startswith("Take [Cipmox] 500 mg 1 capsule")
    assert cipmox["kannada"]
