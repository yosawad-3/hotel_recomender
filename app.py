import numpy as np
import pandas as pd
import streamlit as st
from pathlib import Path

st.set_page_config(page_title="Egypt Hotels", page_icon="🏨", layout="wide")
DATA = Path(__file__).parent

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
    "wifi": "WiFi", "parking": "Parking", "room_service": "Room service",
    "wheelchair": "Wheelchair access", "hot_tub": "Hot tub",
}
W = {k: v[1] for k, v in ROOM_FAC.items()}
MAX_PCT = sum(W.values())  # 84 -> max possible surcharge


def calc_price(base, facilities):
    """Live price = base_price x (1 + sum of selected facility %)."""
    return round(base * (1 + sum(W[f] for f in facilities) / 100), 2)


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
    h = h[h.region.isin(regions) & (h.rating >= min_rating)]
    for f in facs:
        h = h[h[f] == 1]
    if h.empty:
        return h
    amen = h[list(HOTEL_FAC)].sum(axis=1) / len(HOTEL_FAC)
    pop = np.log1p(h.reviews_count) / np.log1p(hotels.reviews_count.max())
    opts = h.matching_rooms / h.matching_rooms.max()
    h = h.assign(score=0.50 * h.rating / 5 + 0.20 * pop + 0.20 * opts + 0.10 * amen)
    return h.sort_values("score", ascending=False)


# ---------------------------------------------------------------- sidebar: step 1 = budget
st.session_state.setdefault("hotel_id", None)
st.session_state.setdefault("n_show", 9)
top = int(rooms.base_price.max() * (1 + MAX_PCT / 100)) + 1

with st.sidebar:
    st.header("🔎 ابحث")
    with st.form("search_form"):
        min_b, max_b = st.slider("الميزانية لليلة (USD)", 0, top, (30, 200), step=5)
        nights = st.number_input("عدد الليالي", 1, 60, 1)
        c1, c2 = st.columns(2)
        adults = c1.number_input("بالغين", 1, 6, 2)
        children = c2.number_input("أطفال", 0, 4, 0)
        all_regions = sorted(hotels.region.unique())
        regions = st.multiselect("المنطقة", all_regions, default=all_regions)
        min_rating = st.slider("أقل تقييم", 2.5, 5.0, 3.0, step=0.1)
        facs = st.multiselect("مميزات الفندق", list(HOTEL_FAC),
                              format_func=lambda k: HOTEL_FAC[k])
        if st.form_submit_button("بحث", width="stretch"):
            st.session_state.hotel_id = None
            st.session_state.n_show = 9

results = search(min_b, max_b, adults, children, regions, min_rating, tuple(facs))

# ---------------------------------------------------------------- screen A: hotels
if st.session_state.hotel_id is None:
    st.title("🏨 اختار الفندق")
    st.caption(f"{len(results)} فندق مناسب للميزانية ({min_b}$ - {max_b}$) وعدد الأفراد")
    if results.empty:
        st.warning("مفيش فنادق بالمواصفات دي، جرّب توسّع الميزانية أو تقلل الفلاتر.")
    cols = st.columns(3)
    for i, (_, h) in enumerate(results.head(st.session_state.n_show).iterrows()):
        with cols[i % 3].container(border=True):
            st.markdown(f"**{h['name']}**")
            st.caption(f"📍 {h.region}  |  ⭐ {h.rating:.1f}  ({int(h.reviews_count)} reviews)")
            have = [lbl for k, lbl in HOTEL_FAC.items() if h[k] == 1]
            st.write(" • ".join(have) if have else "—")
            st.write(f"يبدأ من **{h.from_price:.0f}$** | {int(h.matching_rooms)} غرفة مناسبة")
            if st.button("اعرض الغرف", key=f"sel_{h.place_id}", width="stretch"):
                st.session_state.hotel_id = h.place_id
                st.rerun()
    if len(results) > st.session_state.n_show:
        if st.button("عرض المزيد"):
            st.session_state.n_show += 9
            st.rerun()

# ---------------------------------------------------------------- screen B: rooms of the chosen hotel
else:
    hid = st.session_state.hotel_id
    h = hotels[hotels.place_id == hid].iloc[0]
    if st.button("⬅ رجوع للفنادق"):
        st.session_state.hotel_id = None
        st.rerun()
    st.title(h["name"])
    st.caption(f"📍 {h.region}  |  ⭐ {h.rating:.1f}")
    st.write(h.short_description if isinstance(h.short_description, str) else "")

    rh = rooms[(rooms.hotel_id == hid) & room_mask(rooms, min_b, max_b, adults, children)]
    sort = st.radio("ترتيب", ["الأرخص", "الأغلى"], horizontal=True)
    rh = rh.sort_values("price_now", ascending=(sort == "الأرخص"))
    if rh.empty:
        st.warning("مفيش غرف في الفندق ده بالميزانية وعدد الأفراد دول.")

    cart = []
    for _, r in rh.iterrows():
        with st.container(border=True):
            left, right = st.columns([3, 2])
            with left:
                st.subheader(f"{r.room_type} — {r.bed_type}")
                st.write(r.room_description)
                st.caption(f"👤 حتى {r.max_adults} بالغين و{r.max_children} أطفال")
                cur = [k for k in W if r[k] == 1]
                sel = st.multiselect("Facilities (عدّل زي ما تحب)", list(W), default=cur,
                                     format_func=lambda k: f"{ROOM_FAC[k][0]} (+{W[k]}%)",
                                     key=f"fac_{r.room_id}")
            price = calc_price(r.base_price, sel)
            with right:
                st.metric("السعر لليلة", f"{price} $",
                          delta=f"+{sum(W[f] for f in sel)}% facilities", delta_color="off")
                if min_b <= price <= max_b:
                    st.success("داخل الميزانية")
                else:
                    st.error("خارج الميزانية — عدّل الـ facilities")
                qty = st.number_input("عدد الغرف", 1, 5, 1, key=f"q_{r.room_id}")
                if st.checkbox("اختار الغرفة دي", key=f"p_{r.room_id}"):
                    cart.append({"الغرفة": f"{r.room_type} ({r.bed_type})", "السعر/ليلة": price,
                                 "العدد": qty, "الإجمالي": round(price * qty * nights, 2)})

    with st.sidebar:
        st.header("🛒 الحجز")
        if cart:
            df = pd.DataFrame(cart)
            st.dataframe(df, hide_index=True, width="stretch")
            st.metric(f"الإجمالي ({nights} ليلة)", f"{df['الإجمالي'].sum():.2f} $")
        else:
            st.info("لسه ما اخترتش غرف")
