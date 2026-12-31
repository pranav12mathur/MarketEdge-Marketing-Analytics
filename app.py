import sqlite3

import streamlit as st
import pandas as pd
import plotly.express as px
from scipy.stats import chi2_contingency
from statsmodels.stats.proportion import proportion_confint
from database import ensure_database, campaign_catalog, load_dashboard

st.set_page_config(page_title='MarketEdge | Campaign Analytics',layout='wide')


@st.cache_data(show_spinner=False)
def catalog(database_path):
    return campaign_catalog(database_path)


@st.cache_data(show_spinner='Querying SQLite…', max_entries=4)
def load(database_path, channels, names, start, end):
    return load_dashboard(database_path, channels, names, start, end)


st.title('MarketEdge | Marketing Intelligence')
st.caption('Campaign performance • customer response • statistical evidence | Synthetic educational data · INR')
try:
    # Automatically rebuild from the bundled CSVs when their content/schema changes.
    database_path = str(ensure_database())
    all_campaigns = catalog(database_path)
except (OSError, ValueError, sqlite3.Error) as exc:
    st.error(f'Unable to initialize SQLite: {exc}')
    st.stop()

page=st.sidebar.radio('Dashboard',['Executive Campaign Overview','Channel Performance','Customer Segment Analysis','Campaign Detail','Statistical Comparison','Data & Definitions'])
channels=st.sidebar.multiselect('Channel',sorted(all_campaigns.Channel_Used.unique()),default=sorted(all_campaigns.Channel_Used.unique()))
names=st.sidebar.multiselect('Campaign',sorted(all_campaigns.Campaign_Name.unique()))
dates=st.sidebar.date_input('Campaign start date',(all_campaigns.Date.min().date(),all_campaigns.Date.max().date()))
if len(dates)!=2: st.stop()
a,b=dates
c,e,p,results=load(database_path,tuple(channels),tuple(names),a.isoformat(),b.isoformat())
if c.empty or e.empty: st.warning('No matching campaigns. Adjust filters.'); st.stop()
def money(x): return f'₹{x:,.0f}' if pd.notna(x) else 'N/A'
def pct(x): return f'{x:.2%}' if pd.notna(x) else 'N/A'
def chart(fig): st.plotly_chart(fig,use_container_width=True)
executive=results['executive']
spend=executive['spend']; revenue=executive['revenue']; conv=executive['Converted']; delivered=executive['Delivered']
if page=='Executive Campaign Overview':
    for col,(label,val) in zip(st.columns(5),[('Campaign spend',money(spend)),('Revenue',money(revenue)),('Delivered',f'{delivered:,}'),('Conversions',f'{conv:,}'),('Conversion rate',pct(executive['conversion_rate']))]): col.metric(label,val)
    st.caption(f'Unique converted customers: {executive["unique_converted"]:,} | Cost per conversion: {money(executive["cost_per_conversion"])} | ROI: {pct(executive["roi"])}')
    l,r=st.columns(2)
    with l:
        fields=['Messages_Sent','Delivered','Opened','Clicked','Lead_Generated','Converted']; chart(px.funnel(x=[executive[f] for f in fields],y=fields,title='Contact funnel'))
    with r: chart(px.bar(results['channel'],x='Channel_Used',y='Conversion rate',title='Conversion rate by channel'))
    chart(px.line(results['monthly'],x='Month',y=['Spend','Revenue'],markers=True,title='Monthly campaign-start spend and purchase-date revenue'))
    st.caption('Spend is assigned to campaign start month, not actual spend timing. All linked contacts and purchases are included for selected campaigns.')
elif page=='Channel Performance':
    g=results['channel']; chart(px.bar(g,x='Channel_Used',y='Conversion rate')); chart(px.bar(g,x='Channel_Used',y='Cost per conversion')); st.dataframe(g,use_container_width=True)
elif page=='Customer Segment Analysis':
    g=results['segment']; chart(px.bar(g,x='Customer_Segment',y='Conversion rate')); e=e.assign(Engagement=pd.cut(e.Prior_Engagement_Score,[-float('inf'),33,66,float('inf')],labels=['Low','Medium','High'])); chart(px.histogram(e,x='Engagement',color=e.Converted.astype(str),barmode='group',title='Response distribution by prior engagement')); st.dataframe(g); st.caption('Segments use supplied pre-campaign attributes; contacts may repeat across campaigns.')
elif page=='Campaign Detail':
    g=results['campaign']; chart(px.bar(g.sort_values('Cost per conversion').head(20),x='Campaign_Name',y='Cost per conversion',title='20 lowest costs per conversion')); st.dataframe(g); name=st.selectbox('Drill into campaign',g.Campaign_Name); sub=e[e.Campaign_Name.eq(name)]; st.dataframe(sub.drop(columns=['Customer_ID','Contact_ID']).head(100)); st.download_button('Download campaign summary',g.to_csv(index=False),'campaign_summary.csv')
elif page=='Statistical Comparison':
    opts=sorted(e.Campaign_Name.unique()); x=st.selectbox('Campaign A',opts); y=st.selectbox('Campaign B',[v for v in opts if v!=x]) if len(opts)>1 else None
    if y is None: st.stop()
    rows=[]; sets=[]
    for n in [x,y]:
        t=e[e.Campaign_Name.eq(n)&e.Delivered.eq(1)]; sets.append(set(t.Customer_ID)); k=int(t.Converted.sum()); total=len(t)
        if not total: st.warning('No delivered contacts.'); st.stop()
        lo,hi=proportion_confint(k,total,method='wilson'); rows.append([n,k,total,k/total,lo,hi])
    df=pd.DataFrame(rows,columns=['Campaign','Converted','Delivered','Rate','95% lower','95% upper']); st.dataframe(df); chart(px.bar(df,x='Campaign',y='Rate',error_y=df['95% upper']-df.Rate,error_y_minus=df.Rate-df['95% lower']))
    if sets[0]&sets[1] or any(e[e.Campaign_Name.eq(n)&e.Delivered.eq(1)].Customer_ID.duplicated().any() for n in [x,y]): st.warning('Repeated customers violate independence; inferential comparison withheld.')
    else:
        table=[[r[1],r[2]-r[1]] for r in rows]
        try:
            _,pv,_,expected=chi2_contingency(table,correction=False)
            if expected.min()<5: st.warning('Expected counts too small for chi-square.')
            else: st.metric('Chi-square p-value',f'{pv:.5f}')
        except ValueError: st.warning('Insufficient variation for test.')
    st.info('Observational comparisons do not establish causal lift. Wilson intervals assume independent contacts and may be optimistic with repeated customers.')
else:
    st.write('Grain: one contact snapshot per Contact_ID; completed purchases linked by Contact_ID. Spend counted once per campaign. Delivery rate = delivered/sent; CTR = clicked/delivered; conversion rate = converted/delivered; cost per conversion = spend/converted; revenue = completed purchase revenue.')
    st.write('Data source: SQLite. The bundled CSVs initialize the database; filters, joins and dashboard business metrics are queried in SQL.')
    st.write('Date filters select campaign start cohorts, not contact dates. No additional conversion window is imposed; supplied linked purchases are used. Synthetic data only.')
    st.dataframe(pd.DataFrame({'Table':['Campaigns','Contacts','Purchases'],'Filtered rows':[len(c),len(e),len(p)]})); st.write('Duplicate contact IDs:',int(e.Contact_ID.duplicated().sum()))
