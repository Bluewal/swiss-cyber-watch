import re,sys;sys.path.insert(0,'collector')
import collect,pages
e=collect.parse_feed(collect.fetch('https://www.nau.ch/sitemap'))
for x in e:
    if re.search(r"54'000|Fast 20'000|Kilchberg|Zermatt sind|Krypto-Mails",x['title']):
        l=pages.lead(x['link']); print('R|',x['date'],x['title'],'| length',len(l),'| names:',sorted(set(re.findall(r'Uni\w* Basel|FMEP|ZMLP|Zentralverband[^.,]{0,60}|Sanatorium Kilchberg|Bergbahnen|SP\b|Newsletter\S*|Rektor\w*|Universität\w*|Staats\w*',l))))
