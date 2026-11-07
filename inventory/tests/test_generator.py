from datetime import date
from zoneinfo import ZoneInfo

from sutra_inventory.generator import generate
from sutra_inventory.tools import with_city_closed, with_sold_out, without_flights

INV = generate(seed=7, start=date(2027, 6, 1), end=date(2027, 6, 10))


def test_inventory_is_labelled_synthetic():
    assert INV.synthetic is True


def test_same_seed_gives_identical_inventory():
    again = generate(seed=7, start=date(2027, 6, 1), end=date(2027, 6, 10))
    assert again.model_dump_json() == INV.model_dump_json()


def test_different_seed_changes_prices():
    other = generate(seed=8, start=date(2027, 6, 1), end=date(2027, 6, 10))
    assert other.model_dump_json() != INV.model_dump_json()


def test_thirteen_cities_with_time_zones_and_mcts():
    assert len(INV.cities) == 13
    assert all(c.mct_minutes >= 45 for c in INV.cities)
    for c in INV.cities:
        ZoneInfo(c.tz)


def test_every_flight_arrives_the_same_local_day_it_departs():
    assert INV.flights
    assert all(f.dep_local.date() == f.arr_local.date() for f in INV.flights)


def test_flight_arrival_matches_duration_across_time_zones():
    tz = {c.code: ZoneInfo(c.tz) for c in INV.cities}
    for f in INV.flights[:200]:
        dep = f.dep_local.replace(tzinfo=tz[f.origin])
        arr = f.arr_local.replace(tzinfo=tz[f.dest])
        assert int((arr - dep).total_seconds() // 60) == f.duration_min


def test_hotels_carry_lcd_policies_and_all_dates():
    hotel = INV.hotels[0]
    assert len(hotel.rate) == 10 and len(hotel.rooms) == 10
    assert any(h.non_refundable for h in INV.hotels)
    assert any(h.lcd_days_before == 14 for h in INV.hotels)


def test_injectors_return_new_inventories():
    sold = with_sold_out(INV, "PAR", [date(2027, 6, 3)])
    assert all(h.rooms["2027-06-03"] == 0 for h in sold.hotels if h.city == "PAR")
    assert any(h.rooms["2027-06-03"] > 0 for h in INV.hotels if h.city == "PAR")

    closed = with_city_closed(INV, "PAR", [date(2027, 6, 3)])
    assert not [f for f in closed.flights if f.dest == "PAR" and f.arr_local.date() == date(2027, 6, 3)]

    gone = without_flights(INV, [INV.flights[0].id])
    assert len(gone.flights) == len(INV.flights) - 1
