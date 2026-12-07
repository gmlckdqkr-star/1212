import requests, time, json, os
H1 = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36", "Accept": "text/csv,*/*"}
H2 = {"User-Agent": "python-requests/2.32"}
R = {}
urls = {
 "graph_csv_browser": ("https://fred.stlouisfed.org/graph/fredgraph.csv?id=M2SL", H1),
 "graph_csv_plain": ("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10", H2),
 "graph_csv_cosd": ("https://fred.stlouisfed.org/graph/fredgraph.csv?id=UNRATE&cosd=2020-01-01", H1),
 "data_txt": ("https://fred.stlouisfed.org/data/UNRATE.txt", H1),
 "download_csv": ("https://fred.stlouisfed.org/series/UNRATE/downloaddata/UNRATE.csv", H1),
 "alfred_csv": ("https://alfred.stlouisfed.org/graph/alfredgraph.csv?id=UNRATE", H1),
 "fred_home": ("https://fred.stlouisfed.org/", H1),
 "oecd_money_plain": ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_MONAGG,/KOR.M.MABM.XDC._Z.N._Z?startPeriod=2026-01", H1),
 "oecd_money_csvlabels": ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_MONAGG,/KOR.M.MABM.XDC._Z.N._Z?startPeriod=2026-01&format=csvfilewithlabels", H2),
 "oecd_money_all": ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_MONAGG,1.0/KOR.M.MABM....?startPeriod=2026-01&format=csvfile", H1),
 "oecd_money_dot": ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_MONAGG,/.M.MABM...?startPeriod=2026-06&format=csvfile", H1),
 "oecd_cpi_jpn": ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,/JPN.M.N.CPI..._T.N.GY?startPeriod=2025-06&format=csvfile", H1),
 "oecd_hicp_ea": ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,/EA20.M.HICP.CPI.PA._T.N.GY?startPeriod=2025-06&format=csvfile", H1),
 "ecb_hicp": ("https://data-api.ecb.europa.eu/service/data/ICP/M.U2.N.000000.4.ANR?lastNObservations=2&format=csvdata", H1),
}
for k, (u, h) in urls.items():
    t = time.time()
    try:
        r = requests.get(u, headers=h, timeout=(6, 20))
        R[k] = dict(status=r.status_code, bytes=len(r.content), sec=round(time.time()-t, 1), head=r.text[:160].replace("\n", " | "), tail=r.text[-120:].replace("\n"," | "))
    except Exception as e:
        R[k] = dict(status="ERR", err=repr(e)[:160], sec=round(time.time()-t, 1))
    print(k, R[k], flush=True); time.sleep(1)
json.dump(R, open(os.path.join(os.path.dirname(__file__), "res_fred2.json"), "w"), indent=1)
