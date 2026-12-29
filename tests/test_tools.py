from evals.harness import Harness


def test_service_area_in_and_out():
    h = Harness()
    assert "est dans la zone" in h.execute("check_service_area", {"postal_code": "six neuf un zéro zéro"})
    out = h.execute("check_service_area", {"postal_code": "38000"})
    assert "hors zone" in out and "Ne prenez pas de rendez-vous" in out
    assert "chiffre par chiffre" in h.execute("check_service_area", {"postal_code": "euh"})


def test_find_slots_respects_day_and_part_of_day():
    h = Harness()
    out = h.execute("find_slots", {"day": "jeudi", "part_of_day": "apres-midi"})
    assert "jeudi 7 janvier à 12 h" in out and "à 8 h" not in out
    # Monday 9:00 now: nothing before 11:00 (2 hours notice)
    assert "lundi 4 janvier à 11 h" in h.execute("find_slots", {})


def test_book_visit_writes_everything_to_crm():
    h = Harness()
    out = h.execute("book_visit", {"slot": "2027-01-07T09:00:00+01:00", "name": "Claire Dubois", "postal_code": "69006",
                                   "address": "12 rue Vauban", "issue": "Devis chauffe-eau"})
    assert out.startswith("Rendez-vous enregistré : jeudi 7 janvier à 9 h")
    contact = next(iter(h.crm.contacts.values()))
    assert contact["phone"] == "+33612345678" and {"appel-ia", "rdv-ia"} <= contact["tags"]
    assert h.crm.appointments[0]["endTime"] == "2027-01-07T10:00:00+01:00"
    assert h.crm.opportunities[contact["id"]]["stageId"] == "STAGE_RDV_PRIS"
    assert "jeudi 7 janvier à 9 h" in h.crm.sms[0]["message"]
    assert h.alerts == []


def test_booking_refused_out_of_area():
    h = Harness()
    out = h.execute("book_visit", {"slot": "2027-01-07T09:00:00+01:00", "name": "X", "postal_code": "75011", "issue": "devis"})
    assert "Hors zone" in out and h.crm.appointments == []


def test_slot_taken_asks_for_another_without_alert():
    h = Harness()
    args = {"slot": "2027-01-07T09:00:00+01:00", "name": "A", "postal_code": "69006", "issue": "devis"}
    h.execute("book_visit", args)
    h.receptionist.calls.clear()
    out = h.execute("book_visit", {**args, "name": "B"})
    assert "vient d'être pris" in out and h.alerts == []


def test_crm_outage_never_confirms_and_alerts():
    h = Harness(fail={"create_appointment"})
    out = h.execute("book_visit", {"slot": "2027-01-07T09:00:00+01:00", "name": "Marc Petit", "postal_code": "69004",
                                   "issue": "devis salle de bain"})
    assert "Ne confirmez PAS" in out
    kind, payload = h.alerts[0]
    assert kind == "booking_failed" and payload["phone"] == "+33612345678" and payload["slot"].startswith("2027-01-07T09")
    assert h.receptionist.state("eval-call").booking_failed


def test_calendar_down_offers_no_slot():
    h = Harness(fail={"free_slots"})
    out = h.execute("find_slots", {})
    assert "Ne proposez aucun créneau" in out and h.alerts[0][0] == "calendar_unavailable"


def test_sms_failure_keeps_booking():
    h = Harness(fail={"send_sms"})
    out = h.execute("book_visit", {"slot": "2027-01-07T09:00:00+01:00", "name": "A", "postal_code": "69006", "issue": "devis"})
    assert out.startswith("Rendez-vous enregistré") and "SMS" not in out
    assert h.alerts[0][0] == "post_booking_step_failed"


def test_price_policy_gives_no_amount():
    h = Harness()
    out = h.execute("price_policy", {"topic": "tableau électrique"})
    assert "aucun prix" in out.lower() and "€" not in out
    assert h.receptionist.state("eval-call").price_asked


def test_unknown_tool():
    assert "inconnu" in Harness().execute("nope", {})
