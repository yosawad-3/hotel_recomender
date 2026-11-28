import datetime as dt
import re
import uuid
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Egypt Hotels", page_icon="🏨", layout="wide")
DATA = Path(__file__).parent
BOOKINGS_FILE = DATA / "bookings.csv"
DEFAULT_RATE = 47.6  # EGP per 1 USD (the rate implied by the hotels dataset)

# ---------------------------------------------------------------- config
ROOM_FAC = {  # column: (label, price increase %)
    "tv": ("TV", 5), "ac": ("AC", 10), "balcony": ("Balcony", 15),
    "safe": ("Safe", 3), "hair_dryer": ("Hair dryer", 2),
    "kettle_coffee_maker": ("Kettle / Coffee maker", 4), "desk": ("Desk", 4),
    "bathtub": ("Bathtub", 8), "private_jacuzzi": ("Private jacuzzi", 15),
    "kitchenette": ("Kitchenette", 12), "room_service_24h": ("24h room service", 6),
}
HOTEL_FAC = {
    "pool": "Pool", "pool_with_view": "Pool with view", "fitness": "Fitness",
    "wifi": "Wi-Fi", "parking": "Parking", "room_service": "Room service",
    "wheelchair": "Wheelchair access", "hot_tub": "Hot tub",
}
W = {k: v[1] for k, v in ROOM_FAC.items()}
MAX_PCT = sum(W.values())  # 84 -> max possible surcharge


def calc_price(base, facilities):
    """Live price (USD) = base_price x (1 + sum of selected facility %)."""
    return round(base * (1 + sum(W[f] for f in facilities) / 100), 2)


def money(usd, cur, rate, d=2):
    """Format a USD amount in the chosen currency."""
    return f"${usd:,.{d}f}" if cur == "USD" else f"EGP {usd * rate:,.0f}"


# ---------------------------------------------------------------- stage 0: load once
@st.cache_data
def load():
    hotels = pd.read_csv(DATA / "hotels_with_features.csv")
    rooms = pd.read_csv(DATA / "hotel_rooms.csv")
    rooms["fac_pct"] = sum(rooms[k] * w for k, w in W.items())
    rooms["price_now"] = (rooms.base_price * (1 + rooms.fac_pct / 100)).round(2)
    return hotels, rooms


hotels, rooms = load()


# ---------------------------------------------------------------- stage 1+2: filter rooms -> hotels -> rank
def room_mask(df, min_b, max_b, adults, children):
    # a room fits the budget if its price range [base, base*1.84] overlaps [min_b, max_b]
    return ((df.base_price <= max_b) & (df.base_price * (1 + MAX_PCT / 100) >= min_b)
            & (df.max_adults >= adults) & (df.max_children >= children))


@st.cache_data
def search(min_b, max_b, adults, children, regions, min_rating, facs):
    r = rooms[room_mask(rooms, min_b, max_b, adults, children)]
    agg = r.groupby("hotel_id").agg(matching_rooms=("room_id", "size"),
                                    from_price=("base_price", "min"))
    h = hotels.merge(agg, left_on="place_id", right_index=True)  # only hotels with a fitting room
    h = h[h.region_en.isin(regions) & (h.rating >= min_rating)]
    for f in facs:
        h = h[h[f] == 1]
    if h.empty:
        return h
    amen = h[list(HOTEL_FAC)].sum(axis=1) / len(HOTEL_FAC)
    pop = np.log1p(h.reviews_count) / np.log1p(hotels.reviews_count.max())
    opts = h.matching_rooms / h.matching_rooms.max()
    h = h.assign(score=0.50 * h.rating / 5 + 0.20 * pop + 0.20 * opts + 0.10 * amen)
    return h.sort_values("score", ascending=False)


def reset_selection():
    for k in list(st.session_state.keys()):
        if k.startswith(("p_", "q_", "fac_")):
            del st.session_state[k]


def save_booking(rec):
    try:
        pd.DataFrame([rec]).to_csv(BOOKINGS_FILE, mode="a", header=not BOOKINGS_FILE.exists(),
                                   index=False, encoding="utf-8")
        return True
    except OSError:
        return False


# ---------------------------------------------------------------- session state
st.session_state.setdefault("hotel_id", None)
st.session_state.setdefault("n_show", 9)
st.session_state.setdefault("bud_usd", (30.0, 200.0))  # budget is stored in USD, shown in any currency
st.session_state.setdefault("booking", None)
top_usd = int(rooms.base_price.max() * (1 + MAX_PCT / 100)) + 1

# ---------------------------------------------------------------- sidebar: step 1 = currency + budget
with st.sidebar:
    st.header("🔎 Search")
    cur = st.radio("Currency", ["USD", "EGP"], horizontal=True, key="cur")
    rate = st.number_input("Exchange rate (EGP per 1 USD)", 10.0, 200.0, DEFAULT_RATE, 0.1, key="rate")
    other = "EGP" if cur == "USD" else "USD"
    factor = 1.0 if cur == "USD" else rate
    step = 5 if cur == "USD" else 250
    top_disp = int(np.ceil(top_usd * factor / step) * step)
    bkey = f"bud_{cur}"
    if st.session_state.get("last_cur") != cur:  # currency changed -> convert the current budget
        lo, hi = st.session_state.bud_usd
        st.session_state[bkey] = (int(round(lo * factor / step) * step),
                                  int(round(hi * factor / step) * step))
        st.session_state["last_cur"] = cur
    a, b = st.session_state[bkey]
    st.session_state[bkey] = (min(a, top_disp), min(b, top_disp))
    lo_d, hi_d = st.slider(f"Budget per night ({cur})", 0, top_disp, step=step, key=bkey)
    min_b, max_b = lo_d / factor, hi_d / factor  # always work in USD internally
    st.session_state.bud_usd = (min_b, max_b)
    st.caption(f"≈ {money(min_b, other, rate, 0)} – {money(max_b, other, rate, 0)} per night")

    with st.form("search_form"):
        nights = st.number_input("Nights", 1, 60, 1)
        c1, c2 = st.columns(2)
        adults = c1.number_input("Adults", 1, 6, 2)
        children = c2.number_input("Children", 0, 4, 0)
        all_regions = sorted(hotels.region_en.unique())
        regions = st.multiselect("Region", all_regions, default=all_regions)
        min_rating = st.slider("Minimum rating", 2.5, 5.0, 3.0, step=0.1)
        facs = st.multiselect("Hotel amenities", list(HOTEL_FAC), format_func=lambda k: HOTEL_FAC[k])
        if st.form_submit_button("Search", width="stretch"):
            st.session_state.hotel_id = None
            st.session_state.n_show = 9

results = search(min_b, max_b, adults, children, regions, min_rating, tuple(facs))

# ---------------------------------------------------------------- screen C: booking confirmation
if st.session_state.booking:
    bk = st.session_state.booking
    st.title("✅ Booking submitted")
    st.success(f"Thank you, {bk['guest_name']}! Your booking reference is **{bk['booking_id']}**.")
    st.subheader(bk["hotel_name"])
    st.write(f"Check-in: **{bk['check_in']}**  |  Check-out: **{bk['check_out']}**  |  "
             f"{bk['nights']} night(s)  |  {bk['adults']} adult(s), {bk['children']} child(ren)")
    st.dataframe(pd.DataFrame(bk["lines"]), hide_index=True, width="stretch")
    st.metric("Total", money(bk["total_usd"], bk["currency"], bk["rate"]),
              delta=f"≈ {money(bk['total_usd'], 'EGP' if bk['currency'] == 'USD' else 'USD', bk['rate'])}",
              delta_color="off")
    if not bk["saved"]:
        st.warning("The booking could not be saved on the server, please keep this confirmation.")
    receipt = (f"BOOKING CONFIRMATION\nReference: {bk['booking_id']}\nHotel: {bk['hotel_name']}\n"
               f"Guest: {bk['guest_name']} ({bk['email']})\nCheck-in: {bk['check_in']}\n"
               f"Check-out: {bk['check_out']}\nNights: {bk['nights']}\nRooms: {bk['rooms']}\n"
               f"Total: ${bk['total_usd']:,.2f} (EGP {bk['total_usd'] * bk['rate']:,.0f})\n")
    st.download_button("⬇ Download confirmation", receipt, file_name=f"{bk['booking_id']}.txt")
    if st.button("Make a new booking"):
        st.session_state.booking = None
        st.session_state.hotel_id = None
        reset_selection()
        st.rerun()
    st.stop()

# ---------------------------------------------------------------- screen A: hotels
if st.session_state.hotel_id is None:
    st.title("🏨 Choose your hotel")
    st.caption(f"{len(results)} hotels match your budget "
               f"({money(min_b, cur, rate, 0)} – {money(max_b, cur, rate, 0)} per night) and party size")
    if results.empty:
        st.warning("No hotels match these criteria. Try widening the budget or removing some filters.")
    cols = st.columns(3)
    for i, (_, h) in enumerate(results.head(st.session_state.n_show).iterrows()):
        with cols[i % 3].container(border=True):
            st.markdown(f"**{h['name_en']}**")
            st.caption(f"📍 {h.region_en}  |  ⭐ {h.rating:.1f}  |  {h.hotel_type_en.title()}")
            have = [lbl for k, lbl in HOTEL_FAC.items() if h[k] == 1]
            st.write(" • ".join(have) if have else "Basic services")
            st.write(f"From **{money(h.from_price, cur, rate, 0)}** per night "
                     f"(≈ {money(h.from_price, other, rate, 0)}) | {int(h.matching_rooms)} matching rooms")
            with st.expander("Description"):
                st.write(h.description_en)
            if st.button("View rooms", key=f"sel_{h.place_id}", width="stretch"):
                st.session_state.hotel_id = h.place_id
                st.rerun()
    if len(results) > st.session_state.n_show:
        if st.button("Show more"):
            st.session_state.n_show += 9
            st.rerun()

# ---------------------------------------------------------------- screen B: rooms of the chosen hotel
else:
    hid = st.session_state.hotel_id
    h = hotels[hotels.place_id == hid].iloc[0]
    if st.button("⬅ Back to hotels"):
        st.session_state.hotel_id = None
        st.rerun()
    st.title(h["name_en"])
    st.caption(f"📍 {h.region_en}  |  ⭐ {h.rating:.1f}  |  {h.hotel_type_en.title()}  |  {h.meal_plan_en}")
    st.write(h.description_en)

    rh = rooms[(rooms.hotel_id == hid) & room_mask(rooms, min_b, max_b, adults, children)]
    sort = st.radio("Sort rooms", ["Cheapest first", "Most expensive first"], horizontal=True)
    rh = rh.sort_values("price_now", ascending=(sort == "Cheapest first"))
    if rh.empty:
        st.warning("No rooms in this hotel match your budget and party size.")

    cart = []
    for _, r in rh.iterrows():
        with st.container(border=True):
            left, right = st.columns([3, 2])
            with left:
                st.subheader(f"{r.room_type} — {r.bed_type}")
                st.write(r.room_description)
                st.caption(f"👤 Up to {r.max_adults} adults and {r.max_children} children")
                cur_fac = [k for k in W if r[k] == 1]
                sel = st.multiselect("Room facilities (customize as you like)", list(W), default=cur_fac,
                                     format_func=lambda k: f"{ROOM_FAC[k][0]} (+{W[k]}%)",
                                     key=f"fac_{r.room_id}")
            price = calc_price(r.base_price, sel)
            with right:
                st.metric("Price per night", money(price, cur, rate),
                          delta=f"+{sum(W[f] for f in sel)}% facilities", delta_color="off")
                st.caption(f"≈ {money(price, other, rate)}")
                if min_b <= price <= max_b:
                    st.success("Within your budget")
                else:
                    st.error("Outside your budget — adjust the facilities")
                qty = st.number_input("Number of rooms", 1, 5, 1, key=f"q_{r.room_id}")
                if st.checkbox("Select this room", key=f"p_{r.room_id}"):
                    cart.append({"room": f"{r.room_type} ({r.bed_type})",
                                 "facilities": ", ".join(ROOM_FAC[f][0] for f in sel) or "None",
                                 "price_usd": price, "qty": int(qty)})

    total_usd = sum(c["price_usd"] * c["qty"] * nights for c in cart)

    with st.sidebar:
        st.header("🛒 Your selection")
        if cart:
            df = pd.DataFrame([{"Room": c["room"], f"Price/night ({cur})":
                                round(c["price_usd"] * factor, 2 if cur == "USD" else 0),
                                "Qty": c["qty"]} for c in cart])
            st.dataframe(df, hide_index=True, width="stretch")
            st.metric(f"Total ({nights} night(s))", money(total_usd, cur, rate),
                      delta=f"≈ {money(total_usd, other, rate)}", delta_color="off")
        else:
            st.info("No rooms selected yet")

    # ------------------------------------------------------------ booking form + submit button
    st.divider()
    st.header("📝 Complete your booking")
    st.caption("One booking covers rooms from a single hotel. Select your rooms above, then fill in your details.")
    if not cart:
        st.info("Select at least one room above to enable booking.")
    with st.form("booking_form"):
        f1, f2 = st.columns(2)
        guest_name = f1.text_input("Full name")
        email = f2.text_input("Email")
        phone = f1.text_input("Phone number (optional)")
        check_in = f2.date_input("Check-in date", value=dt.date.today() + dt.timedelta(days=7),
                                 min_value=dt.date.today())
        notes = st.text_area("Special requests (optional)")
        submitted = st.form_submit_button("✅ Submit booking", disabled=not cart, width="stretch")

    if submitted:
        errors = []
        if len(guest_name.strip()) < 2:
            errors.append("Please enter your full name.")
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email.strip()):
            errors.append("Please enter a valid email address.")
        if phone.strip() and len(re.sub(r"\D", "", phone)) < 7:
            errors.append("Please enter a valid phone number.")
        if errors:
            for e in errors:
                st.error(e)
        else:
            booking_id = f"BK-{dt.datetime.now():%y%m%d}-{uuid.uuid4().hex[:6].upper()}"
            check_out = check_in + dt.timedelta(days=int(nights))
            lines = [{"Room": c["room"], "Facilities": c["facilities"], "Qty": c["qty"],
                      "Price/night (USD)": c["price_usd"],
                      "Line total (USD)": round(c["price_usd"] * c["qty"] * nights, 2)} for c in cart]
            rooms_txt = "; ".join(f"{c['room']} x{c['qty']} @ ${c['price_usd']:.2f}" for c in cart)
            rec = {"booking_id": booking_id, "created_at": dt.datetime.now().isoformat(timespec="seconds"),
                   "hotel_id": hid, "hotel_name": h["name_en"], "guest_name": guest_name.strip(),
                   "email": email.strip(), "phone": phone.strip(), "check_in": check_in.isoformat(),
                   "check_out": check_out.isoformat(), "nights": int(nights), "adults": int(adults),
                   "children": int(children), "rooms": rooms_txt, "total_usd": round(total_usd, 2),
                   "total_egp": round(total_usd * rate), "exchange_rate": rate,
                   "special_requests": notes.strip()}
            saved = save_booking(rec)
            st.session_state.booking = {**rec, "saved": saved, "lines": lines, "currency": cur, "rate": rate}
            st.rerun()
