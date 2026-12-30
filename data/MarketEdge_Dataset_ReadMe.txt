MARKETEDGE MARKETING CAMPAIGN PROJECT DATASET — CORRECTED VERSION
Synthetic educational data only. No real customer information is included.
Currency: INR (₹). Date coverage: 2024–2025.

FILES AND GRAIN
1. MarketEdge_Campaigns.csv — one row per campaign. Primary key: Campaign_ID.
2. MarketEdge_Customers.csv — one row per customer. Primary key: Customer_ID.
3. MarketEdge_Channels.csv — one row per marketing channel. Primary key: Channel_ID.
4. MarketEdge_ContactEvents.csv — one row per customer-campaign contact. Primary key: Contact_ID.
5. MarketEdge_Purchases.csv — one row per completed purchase. Primary key: Purchase_ID.

RELATIONSHIPS
Campaigns[Campaign_ID] 1:* ContactEvents[Campaign_ID]
Customers[Customer_ID] 1:* ContactEvents[Customer_ID]
Channels[Channel_ID] 1:* Campaigns[Channel_ID]
Channels[Channel_ID] 1:* ContactEvents[Channel_ID]
ContactEvents[Contact_ID] 1:0..1 Purchases[Contact_ID]
Campaigns[Campaign_ID] 1:* Purchases[Campaign_ID]
Customers[Customer_ID] 1:* Purchases[Customer_ID]

KEY DEFINITIONS
- ContactEvents grain is one row per customer-campaign contact.
- Messages_Sent, Delivered, Opened, Clicked, Lead_Generated and Converted are 0/1 flags/counts per contact row.
- Delivery Rate = SUM(Delivered) / SUM(Messages_Sent).
- Click-through Rate (contact-based) = SUM(Clicked) / SUM(Delivered).
- Lead Rate = SUM(Lead_Generated) / SUM(Clicked), if that denominator is non-zero.
- Contact Conversion Rate = SUM(Converted) / SUM(Delivered).
- Unique conversions = count distinct Customer_ID among converted contacts, or count converted Contact_ID depending on the stated metric.
- Purchases contains completed purchases linked to the converted contact via Contact_ID.
- Revenue = SUM(Purchases[Revenue]); Average Order Value = SUM(Revenue) / COUNT(Purchase_ID).
- Cost per Conversion = campaign spend / converted contacts. Aggregate campaign spend once per campaign; do not sum duplicated campaign spend after joining to contact rows.
- Campaigns[Campaign_Spend] is numeric INR spend. Acquisition_Cost is a formatted text display copy; use Campaign_Spend for calculations.
- Campaigns[Impressions] is a separate synthetic campaign-level advertising impression metric. It is NOT the same as Delivered_Contacts.
- Campaigns[Clicks] is the total contact-level Clicked count for the campaign. For contact-based CTR, use ContactEvents; for media-impression CTR, use Campaigns[Clicks] / Campaigns[Impressions] and clearly label the metric.
- Campaigns[Conversion_Rate], Revenue, ROI and other summary fields are campaign-level summaries. Use fact tables for detailed analysis.
- ROI = (Revenue - Campaign_Spend) / Campaign_Spend.
- The contact table is a one-row-per-contact funnel snapshot, not an event log with a separate row for each event.
- Observational data does not prove causal lift. Discuss differences in audience, timing and targeting.
- Prior customer engagement and purchase frequency are synthetic pre-campaign attributes.
