# Egypt Hotels Finder

Streamlit app to pick a hotel and then a room in Egypt, based on budget, number of guests, hotel amenities and room facilities. The whole interface and all hotel data shown to the user are in English.

## Features
- **Currency switch (USD / EGP):** the user picks the currency, sets the min / max nightly budget, and the equivalent in the other currency is shown automatically. All prices in the app are shown in the chosen currency with the other one next to them. The exchange rate can be edited (default 47.6 EGP per USD).
- **Search:** rooms are filtered first (budget, adults, children), then hotels that have a fitting room are ranked by rating, popularity, room options and amenities.
- **Customizable rooms:** each room's facilities can be added or removed and the price updates live: `price = base_price x (1 + sum of selected facility % / 100)`.
- **Booking:** select rooms and quantity, enter guest details and press **Submit booking**. The app creates a booking reference, saves the booking to `bookings.csv` and offers a downloadable confirmation.

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Files
- `app.py` - the Streamlit app
- `hotels_with_features.csv` - hotels data (1465 hotels; English columns: `name_en`, `region_en`, `hotel_type_en`, `meal_plan_en`, `description_en`)
- `hotel_rooms.csv` - rooms data (10171 rooms, linked by `hotel_id` = `place_id`)
- `requirements.txt` - dependencies
- `bookings.csv` - created automatically when the first booking is submitted (ignored by git)

## Deploy
Push this repo to GitHub, then create the app on [share.streamlit.io](https://share.streamlit.io) with main file `app.py`.
Note: on Streamlit Community Cloud the file system is temporary, so `bookings.csv` may be reset when the app restarts. For permanent storage connect a database or Google Sheets.
