import streamlit as st
import pandas as pd
import plotly.express as px
from scipy.stats import chi2_contingency
from statsmodels.stats.proportion import proportion_confint
from pathlib import Path
st.set_page_config(page_title='MarketEdge | Campaign Analytics',layout='wide')
@st.cache_data
def load():
    def read(n): return pd.read_csv(Path(__file__).parent/'data'/f'MarketEdge_{n}.csv')
    c,u,h,e,p=[read(n) for n in ['Campaigns','Customers','Channels','ContactEvents','Purchases']]
    c['Date']=pd.to_datetime(c.Date); e['Contact_Date']=pd.to_datetime(e.Contact_Date); p['Purchase_Date']=pd.to_datetime(p.Purchase_Date)
    e=e.merge(u[['Customer_ID','Customer_Segment','Prior_Engagement_Score','Prior_Purchase_Frequency']],on='Customer_ID',validate='many_to_one').merge(c[['Campaign_ID','Campaign_Name']],on='Campaign_ID',validate='many_to_one')
    return c,e,p
c,e,p=load()
st.title('MarketEdge | Marketing Intelligence')
st.caption('Campaign performance • customer response • statistical evidence | Synthetic educational data · INR')
page=st.sidebar.radio('Dashboard',['Executive Campaign Overview','Channel Performance','Customer Segment Analysis','Campaign Detail','Statistical Comparison','Data & Definitions'])
channels=st.sidebar.multiselect('Channel',sorted(c.Channel_Used.unique()),default=sorted(c.Channel_Used.unique()))
names=st.sidebar.multiselect('Campaign',sorted(c.Campaign_Name.unique()))
dates=st.sidebar.date_input('Campaign start date',(c.Date.min().date(),c.Date.max().date()))
if len(dates)!=2: st.stop()
a,b=map(pd.Timestamp,dates)
c=c[c.Channel_Used.isin(channels)&c.Date.between(a,b)]
if names: c=c[c.Campaign_Name.isin(names)]
e=e[e.Campaign_ID.isin(c.Campaign_ID)]; p=p[p.Contact_ID.isin(e.Contact_ID)&p.Purchase_Status.eq('Completed')]
if c.empty or e.empty: st.warning('No matching campaigns. Adjust filters.'); st.stop()
def ratio(a,b): return a/b if b else float('nan')
def money(x): return f'₹{x:,.0f}' if pd.notna(x) else 'N/A'
def pct(x): return f'{x:.2%}' if pd.notna(x) else 'N/A'
def summarize(key):
    g=e.groupby(key).agg(Sent=('Messages_Sent','sum'),Delivered=('Delivered','sum'),Clicks=('Clicked','sum'),Conversions=('Converted','sum')).reset_index(); g['Conversion rate']=g.Conversions/g.Delivered.replace(0,float('nan')); return g
def chart(fig): st.plotly_chart(fig,use_container_width=True)
spend=c.Campaign_Spend.sum(); revenue=p.Revenue.sum(); conv=e.Converted.sum(); delivered=e.Delivered.sum()
if page=='Executive Campaign Overview':
    for col,(label,val) in zip(st.columns(5),[('Campaign spend',money(spend)),('Revenue',money(revenue)),('Delivered',f'{delivered:,}'),('Conversions',f'{conv:,}'),('Conversion rate',pct(ratio(conv,delivered)))]): col.metric(label,val)
    st.caption(f'Unique converted customers: {e.loc[e.Converted.eq(1),"Customer_ID"].nunique():,} | Cost per conversion: {money(ratio(spend,conv))} | ROI: {pct(ratio(revenue-spend,spend))}')
    l,r=st.columns(2)
    with l:
        fields=['Messages_Sent','Delivered','Opened','Clicked','Lead_Generated','Converted']; chart(px.funnel(x=[e[f].sum() for f in fields],y=fields,title='Contact funnel'))
    with r: chart(px.bar(summarize('Channel_Used'),x='Channel_Used',y='Conversion rate',title='Conversion rate by channel'))
    m=c.assign(Month=c.Date.dt.to_period('M').astype(str)).groupby('Month').Campaign_Spend.sum().rename('Spend').to_frame(); rev=p.assign(Month=p.Purchase_Date.dt.to_period('M').astype(str)).groupby('Month').Revenue.sum(); m=m.join(rev,how='outer').fillna(0).sort_index(); chart(px.line(m.reset_index(),x='Month',y=['Spend','Revenue'],markers=True,title='Monthly campaign-start spend and purchase-date revenue'))
    st.caption('Spend is assigned to campaign start month, not actual spend timing. All linked contacts and purchases are included for selected campaigns.')
elif page=='Channel Performance':
    g=summarize('Channel_Used').merge(c.groupby('Channel_Used').Campaign_Spend.sum().rename('Spend'),on='Channel_Used'); g['Cost per conversion']=g.Spend/g.Conversions.replace(0,float('nan')); g['CTR']=g.Clicks/g.Delivered.replace(0,float('nan')); chart(px.bar(g,x='Channel_Used',y='Conversion rate')); chart(px.bar(g,x='Channel_Used',y='Cost per conversion')); st.dataframe(g,use_container_width=True)
elif page=='Customer Segment Analysis':
    g=summarize('Customer_Segment'); chart(px.bar(g,x='Customer_Segment',y='Conversion rate')); e=e.assign(Engagement=pd.cut(e.Prior_Engagement_Score,[-float('inf'),33,66,float('inf')],labels=['Low','Medium','High'])); chart(px.histogram(e,x='Engagement',color=e.Converted.astype(str),barmode='group',title='Response distribution by prior engagement')); st.dataframe(g); st.caption('Segments use supplied pre-campaign attributes; contacts may repeat across campaigns.')
elif page=='Campaign Detail':
    g=summarize('Campaign_Name').merge(c[['Campaign_Name','Campaign_Spend']],on='Campaign_Name'); g['Cost per conversion']=g.Campaign_Spend/g.Conversions.replace(0,float('nan')); chart(px.bar(g.sort_values('Cost per conversion').head(20),x='Campaign_Name',y='Cost per conversion',title='20 lowest costs per conversion')); st.dataframe(g); name=st.selectbox('Drill into campaign',g.Campaign_Name); sub=e[e.Campaign_Name.eq(name)]; st.dataframe(sub.drop(columns=['Customer_ID','Contact_ID']).head(100)); st.download_button('Download campaign summary',g.to_csv(index=False),'campaign_summary.csv')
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
    st.write('Date filters select campaign start cohorts, not contact dates. No additional conversion window is imposed; supplied linked purchases are used. Synthetic data only.')
    st.dataframe(pd.DataFrame({'Table':['Campaigns','Contacts','Purchases'],'Filtered rows':[len(c),len(e),len(p)]})); st.write('Duplicate contact IDs:',int(e.Contact_ID.duplicated().sum()))
