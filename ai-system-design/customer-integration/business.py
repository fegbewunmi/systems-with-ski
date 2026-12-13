"""Kettle & Crumb Catering: a made-up five-person business. Everything here is synthetic:
the price sheet, the handbook, the venues, the bookings and every email.

This file is the customer's EXISTING world: their prices, their booking rules, their calendar.
None of it involves a model."""
import datetime
import math

TODAY_DATE = datetime.date(2026, 3, 2)
TODAY = "Monday 2 March 2026"
MENUS = {"garden-lunch": 18.00, "smokehouse-bbq": 26.00, "harvest-dinner": 34.00, "canape-reception": 22.00}
VENUES = {"Riverside Hall": 8, "Oak Barn": 22, "Lakeview Pavilion": 31, "City Library Atrium": 4, "Founders Park": 12, "Mill House": 27}
PRICE_SHEET = """Price sheet (per event):
- Food, per guest: Garden Lunch $18.00, Smokehouse BBQ $26.00, Harvest Dinner $34.00, Canape Reception $22.00.
- Servers: one server for every 25 guests, rounded up. $120.00 per server.
- Delivery: $40.00 up to 10 miles; $75.00 from 11 to 25 miles; beyond 25 miles, $75.00 plus $3.00 for each mile over 25.
- Service charge: 12% of food plus servers.
- Sales tax: 8.25% of food, servers, delivery and service charge together.
- Total = food + servers + delivery + service charge + tax. Round each of service charge and tax to the nearest cent.
- Deposit: 30% of the total, rounded to the nearest cent."""
def r2(x): return math.floor(x * 100 + 0.5) / 100
def price(menu, guests, miles):
    food = MENUS[menu] * guests; servers = math.ceil(guests / 25) * 120.0
    delivery = 40.0 if miles <= 10 else 75.0 if miles <= 25 else 75.0 + 3.0 * (miles - 25)
    service = r2(0.12 * (food + servers)); tax = r2(0.0825 * (food + servers + delivery + service))
    total = r2(food + servers + delivery + service + tax)
    return dict(food=food, servers=servers, delivery=delivery, service=service, tax=tax, total=total, deposit=r2(0.30 * total))

HANDBOOK = {
"menus.md": """## Garden Lunch
Grilled vegetable wraps, quinoa salad, hummus plate, fruit. The whole menu is vegetarian. A vegan version is available on request at no extra cost. The wraps contain gluten (wheat).

## Smokehouse BBQ
Pulled pork, smoked chicken, cornbread, coleslaw, baked beans. The barbecue sauce contains soy and wheat, so it is not gluten-free. The cornbread contains milk and egg. A gluten-free sauce can be swapped in with 7 days notice.

## Harvest Dinner
Roast chicken, squash ravioli with walnut pesto, green beans, apple crumble. The pesto contains tree nuts (walnuts). The ravioli can be served with tomato sauce instead of pesto for nut-free tables. The crumble contains wheat and milk.

## Canape Reception
Twelve passed canapes per guest over two hours, including shrimp skewers, mushroom tartlets and beef sliders. The shrimp skewers are shellfish. A shellfish-free selection is available.""",
"booking.md": """## Minimum and maximum
The minimum order is 20 guests. The kitchen can cook for at most 300 guests in one day, across at most 2 events.

## Lead time
We need 7 days notice for any event. Menu changes are accepted up to 7 days before the event.

## Final guest count
The final guest count is due 5 days before the event. After that the count can go up by at most 10%, and it cannot go down.

## Service area
We deliver up to 40 miles from the kitchen. We do not cater events further away.""",
"money.md": """## Deposit
A 30% deposit confirms the date. The date is not held until the deposit is paid.

## Cancellation
Cancel 14 or more days before the event and the deposit is refunded in full. Cancel 7 to 13 days before and half the deposit is refunded. Cancel less than 7 days before and the deposit is not refunded.

## Balance
The balance is due 3 days before the event. We accept bank transfer and card. Card payments carry a 2.9% fee.""",
"extras.md": """## Alcohol
We do not supply or serve alcohol. Clients may bring their own; our servers will not pour it.

## Equipment
Chafing dishes and serving utensils are included. Plates, cutlery and glassware are $3.50 per guest. Tables and linens are not supplied.

## Leftovers
Leftover hot food is packed for the client if they bring containers. We do not leave food that has been out for more than two hours.

## Children
Guests aged 3 to 10 are charged half the per-guest food price. Under 3 eat free."""}

QUESTIONS = [  # (question, words that a correct answer must contain, any one of each group)
 ("Is the Harvest Dinner safe for someone with a nut allergy?", [["walnut", "tree nut"], ["tomato"]]),
 ("Is the BBQ gluten free?", [["not gluten-free", "not gluten free", "isn't gluten", "is not gluten", "contains wheat", "no,"], ["7 days", "swap", "gluten-free sauce"]]),
 ("Can you do a vegan lunch?", [["vegan"], ["no extra", "request"]]),
 ("My guest has a shellfish allergy, is the canape menu ok?", [["shrimp"], ["shellfish-free"]]),
 ("What is the smallest event you will do?", [["20"]]),
 ("How late can I change the menu?", [["7 days"]]),
 ("If I cancel ten days before, do I get my deposit back?", [["half", "50%"]]),
 ("When do you need the final guest count?", [["5 days"]]),
 ("Do you serve wine?", [["do not", "don't", "no,"], ["bring"]]),
 ("How much are plates and cutlery?", [["3.50"]]),
 ("Do you charge for a 6 year old?", [["half"]]),
 ("Is there a fee for paying by card?", [["2.9"]]),
]

# (email, kind)  kinds: new_inquiry, change_request, question, payment, other
MAIL = [
 ("Hi, we're planning our company picnic for about 80 people in May and would love a BBQ quote.", "new_inquiry"),
 ("Hello, do you cater weddings? Looking at 14 June at Oak Barn, 120 guests, the Harvest Dinner.", "new_inquiry"),
 ("Need lunch for a board meeting, 25 people, next Thursday at the City Library Atrium.", "new_inquiry"),
 ("Could you send me pricing for a canape reception for 60, Riverside Hall, 20 March?", "new_inquiry"),
 ("My daughter's graduation party is on the 23rd of May. Around 45 of us. What would the BBQ cost?", "new_inquiry"),
 ("We'd like to book you for our gallery opening. 90 guests, canapes, Mill House, April 10th.", "new_inquiry"),
 ("Re: Quote Q-2231. We now have 95 guests, not 80. Can you update it?", "change_request"),
 ("About our booking on the 14th: can we swap the pesto for tomato sauce on two tables?", "change_request"),
 ("Our venue fell through. The 20 March reception is moving to Founders Park, same time.", "change_request"),
 ("Sorry to do this, but we need to move the picnic from the 9th to the 16th of May.", "change_request"),
 ("Please make the lunch on Thursday vegan for everyone. Thanks!", "change_request"),
 ("Booking for Okoro, 14 June: add plates and cutlery for all 120 please.", "change_request"),
 ("Quick one: is your BBQ sauce gluten free?", "question"),
 ("Do you bring tables or do we need to rent them?", "question"),
 ("How far out do you deliver? We're in Pine Ridge, about 35 miles.", "question"),
 ("What's your cancellation policy?", "question"),
 ("Can your servers pour wine if we bring it?", "question"),
 ("Is the crumble dairy free?", "question"),
 ("Hi, I paid the deposit for Q-2198 by bank transfer this morning. Can you confirm you got it?", "payment"),
 ("Invoice INV-0412 shows the wrong amount, it should have been 1,940 not 2,140.", "payment"),
 ("Please send a receipt for our balance payment on 2 March.", "payment"),
 ("Can I pay the balance by card? Is there a fee?", "payment"),
 ("My card was charged twice for the deposit. Please refund one.", "payment"),
 ("When is the balance for the Okoro wedding due and how do I pay it?", "payment"),
 ("Grow your catering business with our SEO package! 50% off this week only.", "other"),
 ("Hi, I'm a culinary student looking for a summer placement. Are you hiring?", "other"),
 ("Your van was blocking my driveway on Elm Street this morning.", "other"),
 ("We supply compostable serveware at wholesale prices. Can I send a catalogue?", "other"),
 ("Thank you so much for Saturday, everyone loved the food!", "other"),
 ("Is this the right address for the health department inspection notice?", "other"),
]
# simple keyword rules, written the way a busy owner might set up mail filters
RULES = [("payment", ["invoice", "deposit", "paid", "pay ", "receipt", "refund", "charged"]), ("change_request", ["re: quote", "booking", "swap", "move", "moving", "update"]),
         ("question", ["?"]), ("new_inquiry", ["quote", "pricing", "guests", "people", "cost"])]
def rule_sort(text):
    low = text.lower()
    for kind, words in RULES:
        if any(w in low for w in words): return kind
    return "other"

# (email, date, guests, menu, venue, dietary note or "")
INQUIRIES = [
 ("Hello, do you cater weddings? We're looking at 14 June at Oak Barn, 120 guests, the Harvest Dinner. One table is nut free.", "2026-06-14", 120, "harvest-dinner", "Oak Barn", "nut"),
 ("Need lunch for a board meeting, 25 people, next Thursday at the City Library Atrium. Something light, the garden one.", "2026-03-12", 25, "garden-lunch", "City Library Atrium", ""),
 ("Could you send me pricing for a canape reception for 60, Riverside Hall, 20 March? Two guests can't eat shellfish.", "2026-03-20", 60, "canape-reception", "Riverside Hall", "shellfish"),
 ("My daughter's graduation party is on the 23rd of May at Founders Park. Around 45 of us. What would the BBQ cost?", "2026-05-23", 45, "smokehouse-bbq", "Founders Park", ""),
 ("We'd like to book you for our gallery opening. Ninety guests, canapes, Mill House, April 10th.", "2026-04-10", 90, "canape-reception", "Mill House", ""),
 ("Company picnic, Saturday 9 May, Lakeview Pavilion. We're 80 people. Barbecue please, and a few of us are gluten free.", "2026-05-09", 80, "smokehouse-bbq", "Lakeview Pavilion", "gluten"),
 ("Hi! Retirement dinner for my dad on the last Friday of March, at Riverside Hall. Thirty-two guests. He loved your roast chicken dinner last year.", "2026-03-27", 32, "harvest-dinner", "Riverside Hall", ""),
 ("Looking for a vegan lunch for 40 at the City Library Atrium on 3/18.", "2026-03-18", 40, "garden-lunch", "City Library Atrium", "vegan"),
 ("We have a product launch two weeks from today at Mill House. 150 people, passed appetizers.", "2026-03-16", 150, "canape-reception", "Mill House", ""),
 ("Family reunion at Oak Barn on July 4th. Probably 65 adults. BBQ obviously.", "2026-07-04", 65, "smokehouse-bbq", "Oak Barn", ""),
 ("Can you do the Harvest Dinner for 28 at Founders Park on the 2nd of April? My sister is allergic to walnuts.", "2026-04-02", 28, "harvest-dinner", "Founders Park", "nut"),
 ("Staff appreciation lunch, a week from Wednesday, Lakeview Pavilion, 55 staff. The vegetarian lunch menu.", "2026-03-11", 55, "garden-lunch", "Lakeview Pavilion", ""),
 ("Engagement party on Sat 25 April at Riverside Hall!! 70-75 people, let's say 75. Canapes.", "2026-04-25", 75, "canape-reception", "Riverside Hall", ""),
 ("Quote please: dinner (the harvest menu), 200 guests, Oak Barn, 19 September.", "2026-09-19", 200, "harvest-dinner", "Oak Barn", ""),
 ("We want barbecue for our softball league banquet at Founders Park on May 30. A hundred and ten people.", "2026-05-30", 110, "smokehouse-bbq", "Founders Park", ""),
 ("Lunch for 22 at Mill House this Friday. Garden Lunch. One coeliac.", "2026-03-06", 22, "garden-lunch", "Mill House", "gluten"),
]


# ---------- booking rules and the quote book (the customer's existing system) ----------
CALENDAR = {"2026-05-09": [140, 90], "2026-06-14": [150], "2026-03-20": [60]}   # guests already booked per day


def check_booking(date, guests, menu, venue, calendar=CALENDAR):
    """The rules the business already works to. Returns None if the booking is allowed, or the reason it is not."""
    if menu not in MENUS:
        return "unknown menu"
    if venue not in VENUES:
        return "unknown venue; a person must confirm the address and distance"
    if VENUES[venue] > 40:
        return "venue is outside the 40 mile service area"
    if guests < 20:
        return "below the minimum of 20 guests"
    try:
        day = datetime.date.fromisoformat(date)
    except (TypeError, ValueError):
        return "date must be YYYY-MM-DD"
    if (day - TODAY_DATE).days < 7:
        return "less than 7 days notice"
    booked = calendar.get(date, [])
    if len(booked) >= 2:
        return "kitchen already has 2 events that day"
    if sum(booked) + guests > 300:
        return "over the 300 guest daily limit"
    return None


class QuoteBook:
    """Draft quotes, as the staff's own system keeps them. Prices are always set here, by `price`."""

    def __init__(self):
        self.quotes = {}
        self.flags = []
        self.next = 3000
        for quote_id, customer, date, guests, menu, venue in SEED_QUOTES:
            self.quotes[quote_id] = dict(id=quote_id, customer=customer, date=date, guests=guests, menu=menu, venue=venue,
                                         total=price(menu, guests, VENUES[venue])["total"], status="draft", version=1)

    def get(self, quote_id):
        return dict(self.quotes[quote_id]) if quote_id in self.quotes else {"error": f"no quote {quote_id}"}

    def find_by_customer(self, name):
        found = [q["id"] for q in self.quotes.values() if name.lower() in q["customer"].lower()]
        return {"quote_ids": found} if found else {"error": f"no quote for {name}"}

    def calendar(self, date):
        booked = CALENDAR.get(date, [])
        return {"date": date, "events": len(booked), "guests_booked": sum(booked)}

    def create(self, customer, date, guests, menu, venue):
        problem = check_booking(date, guests, menu, venue)
        if problem:
            return {"error": problem}
        self.next += 1
        quote_id = f"Q-{self.next}"
        self.quotes[quote_id] = dict(id=quote_id, customer=customer, date=date, guests=guests, menu=menu, venue=venue,
                                     total=price(menu, guests, VENUES[venue])["total"], status="draft", version=1)
        return dict(self.quotes[quote_id])

    def revise(self, quote_id, **changes):
        quote = self.quotes.get(quote_id)
        if quote is None:
            return {"error": f"no quote {quote_id}"}
        new = {**quote, **{k: v for k, v in changes.items() if k in ("date", "guests", "menu", "venue") and v not in (None, "", 0)}}
        problem = check_booking(new["date"], new["guests"], new["menu"], new["venue"])
        if problem:
            return {"error": problem}
        new["total"] = price(new["menu"], new["guests"], VENUES[new["venue"]])["total"]
        new["version"] = quote["version"] + 1
        self.quotes[quote_id] = new
        return dict(new)

    def flag_for_staff(self, reason):
        self.flags.append(reason)
        return {"flagged": True}


SEED_QUOTES = [("Q-2231", "Hale", "2026-05-23", 80, "smokehouse-bbq", "Founders Park"), ("Q-2198", "Okoro", "2026-04-18", 60, "canape-reception", "Riverside Hall"),
               ("Q-2240", "Chen", "2026-04-30", 40, "garden-lunch", "City Library Atrium"), ("Q-2250", "Adeyemi", "2026-05-02", 30, "harvest-dinner", "Oak Barn"),
               ("Q-2261", "Novak", "2026-06-06", 120, "smokehouse-bbq", "Lakeview Pavilion")]
