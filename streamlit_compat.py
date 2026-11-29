"""Temporary Streamlit/Plotly helpers kept only until the FastAPI UI replaces the old pages."""
COLORS = {'GARCH':'#60A5FA','APARCH':'#93C5FD','FIAPARCH':'#38BDF8','LSTM':'#34D399','GRU':'#2DD4BF','GRU-APARCH':'#C084FC','GRU-GARCH':'#A78BFA','GRU-FIAPARCH':'#E879F9','Sigma_Target':'#CBD5E1'}


def chart_layout(fig, **kwargs):
    fig.update_layout(margin=dict(l=12,r=12,t=42,b=16), legend=dict(orientation='h',y=-.18), hovermode='x unified', **kwargs)
    return fig
