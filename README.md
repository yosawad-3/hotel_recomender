# Egypt Hotels Finder

Streamlit app to pick a hotel and then a room in Egypt, based on budget, number of guests, hotel amenities and room facilities.

## How it works
1. Set the nightly budget (min / max), nights, guests, region, rating and hotel amenities.
2. The app filters **rooms** first, keeps only hotels that have a fitting room, then ranks them (rating, popularity, room options, amenities).
3. Pick a hotel, then customize each room's facilities. The price updates live:
   `price = base_price x (1 + sum of selected facility % / 100)`
4. Select rooms and quantity to see the total for all nights.

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Files
- `app.py` - the Streamlit app
- `hotels_with_features.csv` - hotels data (1465 hotels)
- `hotel_rooms.csv` - rooms data (10171 rooms, linked by `hotel_id` = `place_id`)
- `requirements.txt` - dependencies

## Deploy
Push this repo to GitHub, then create the app on [share.streamlit.io](https://share.streamlit.io) with main file `app.py`.
