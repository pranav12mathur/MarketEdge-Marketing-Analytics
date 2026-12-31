-- MarketEdge: original CSV column names are preserved.
-- Foreign keys are enforced by the importer (PRAGMA foreign_keys = ON).
CREATE TABLE Channels (
    Channel_ID TEXT NOT NULL PRIMARY KEY,
    Channel_Used TEXT NOT NULL UNIQUE
);

CREATE TABLE Customers (
    Customer_ID TEXT NOT NULL PRIMARY KEY,
    Customer_Name TEXT NOT NULL,
    Customer_Segment TEXT NOT NULL,
    Location TEXT NOT NULL,
    Language TEXT NOT NULL,
    Prior_Engagement_Score INTEGER NOT NULL,
    Prior_Purchase_Frequency INTEGER NOT NULL,
    Customer_Since TEXT NOT NULL
);

CREATE TABLE Campaigns (
    Campaign_ID TEXT NOT NULL PRIMARY KEY,
    Campaign_Name TEXT NOT NULL,
    Company TEXT NOT NULL,
    Campaign_Type TEXT NOT NULL,
    Target_Audience TEXT NOT NULL,
    Duration TEXT NOT NULL,
    Channel_ID TEXT NOT NULL REFERENCES Channels(Channel_ID),
    Channel_Used TEXT NOT NULL,
    Customer_Segment TEXT NOT NULL,
    Location TEXT NOT NULL,
    Language TEXT NOT NULL,
    Date TEXT NOT NULL,
    Campaign_Spend REAL NOT NULL CHECK (Campaign_Spend >= 0),
    Acquisition_Cost TEXT NOT NULL,
    Messages_Sent INTEGER NOT NULL,
    Delivered_Contacts INTEGER NOT NULL,
    Clicks INTEGER NOT NULL,
    Impressions INTEGER NOT NULL,
    Conversions INTEGER NOT NULL,
    Conversion_Rate REAL NOT NULL,
    Revenue REAL NOT NULL,
    ROI REAL NOT NULL,
    Engagement_Score REAL NOT NULL
);

CREATE TABLE ContactEvents (
    Contact_ID TEXT NOT NULL PRIMARY KEY,
    Campaign_ID TEXT NOT NULL REFERENCES Campaigns(Campaign_ID),
    Customer_ID TEXT NOT NULL REFERENCES Customers(Customer_ID),
    Channel_ID TEXT NOT NULL REFERENCES Channels(Channel_ID),
    Channel_Used TEXT NOT NULL,
    Contact_Date TEXT NOT NULL,
    Messages_Sent INTEGER NOT NULL CHECK (Messages_Sent IN (0, 1)),
    Delivered INTEGER NOT NULL CHECK (Delivered IN (0, 1)),
    Opened INTEGER NOT NULL CHECK (Opened IN (0, 1)),
    Clicked INTEGER NOT NULL CHECK (Clicked IN (0, 1)),
    Lead_Generated INTEGER NOT NULL CHECK (Lead_Generated IN (0, 1)),
    Converted INTEGER NOT NULL CHECK (Converted IN (0, 1))
);

CREATE TABLE Purchases (
    Purchase_ID TEXT NOT NULL PRIMARY KEY,
    Contact_ID TEXT NOT NULL UNIQUE REFERENCES ContactEvents(Contact_ID),
    Campaign_ID TEXT NOT NULL REFERENCES Campaigns(Campaign_ID),
    Customer_ID TEXT NOT NULL REFERENCES Customers(Customer_ID),
    Channel_ID TEXT NOT NULL REFERENCES Channels(Channel_ID),
    Purchase_Date TEXT NOT NULL,
    Order_Value REAL NOT NULL CHECK (Order_Value >= 0),
    Revenue REAL NOT NULL CHECK (Revenue >= 0),
    Purchase_Status TEXT NOT NULL
);

CREATE INDEX idx_campaign_filter ON Campaigns(Channel_Used, Date);
CREATE INDEX idx_contact_campaign ON ContactEvents(Campaign_ID);
CREATE INDEX idx_contact_customer ON ContactEvents(Customer_ID);
CREATE INDEX idx_purchase_campaign ON Purchases(Campaign_ID);

-- A contact remains a single row after the two many-to-one joins.
CREATE VIEW ContactDetails AS
SELECT e.*, u.Customer_Segment, u.Prior_Engagement_Score,
       u.Prior_Purchase_Frequency, c.Campaign_Name
FROM ContactEvents AS e
JOIN Customers AS u ON u.Customer_ID = e.Customer_ID
JOIN Campaigns AS c ON c.Campaign_ID = e.Campaign_ID;
