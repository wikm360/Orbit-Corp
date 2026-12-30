"""Selects ~300 letters of the Changuleh project and dumps them with attachments and referrals (free, no API)."""

from common import clean, html_to_text, save, sql_json

TARGET = 300
NOT_DELETED = "not exists (select 1 from Entity_Registry r where r.EntityTypeCode={etc} and r.EntityCode=l.EntityCode and r.Deleted=1)"

incoming = sql_json(f"""select 539 etc, l.EntityCode code, l.ImportEntityNumber number, convert(char(10), l.ImportDate, 23) date,
    l.DocSubject subject, l.[From] sender, l.ImportOriginNO origin_no, convert(char(10), l.ImportOriginDate, 23) origin_date
    from Entity_public_import l where {NOT_DELETED.format(etc=539)} and
    (l.DocSubject like N'%چنگوله%' or l.ImportOriginNO like N'CHGL%' or l.[From] like N'%نفت و گاز مهران%')
    order by l.ImportDate desc""")
outgoing = sql_json(f"""select 538 etc, l.EntityCode code, coalesce(nullif(l.ExportEntityNumber,''), l.EntityNumber) number,
    convert(char(10), coalesce(l.ExportDate, l.CreationDate), 23) date, coalesce(nullif(l.DocSubject,''), l.subject) subject,
    l.[To] recipient, l.receivers, cast(l.[text] as nvarchar(max)) html
    from Entity_public_letter l where {NOT_DELETED.format(etc=538)} and
    (l.subject like N'%چنگوله%' or l.DocSubject like N'%چنگوله%' or l.[To] like N'%نفت و گاز مهران%')
    order by coalesce(l.ExportDate, l.CreationDate) desc""")
print("matched: incoming", len(incoming), "outgoing", len(outgoing))

# Same time window on both sides, so that reply chains can actually be found.
merged = sorted(incoming + outgoing, key=lambda r: r.get("date") or "", reverse=True)[:TARGET]
for r in merged:
    for key in ("number", "subject", "sender", "recipient", "origin_no", "receivers"):
        r[key] = clean(r.get(key))
    r["body"] = clean(html_to_text(r.pop("html", None)))
    r["id"] = f"{r['etc']}-{r['code']}"

keys = " or ".join(f"(ETC={e} and EC in ({','.join(str(r['code']) for r in merged if r['etc'] == e) or 0}))" for e in (538, 539))
files = sql_json(f"select concat(ETC,'-',EC) id, DependencyID file_id, DependencyType kind, FileName path, FileSize size from File_Dependency where DependencyType in (4,5) and ({keys})")
keys2 = keys.replace("ETC=", "s.EntityTypeCode=").replace(" EC in", " s.EntityCode in")
referrals = sql_json(f"""select concat(s.EntityTypeCode,'-',s.EntityCode) id, convert(char(19), s.SendDate, 126) sent, sr.RoleName sender,
    rr.RoleName receiver, nullif(r.Description,'') note, convert(char(10), r.ResponseDate, 23) responded
    from Sends s join Send_Receivers r on r.SendCode=s.SendCode
    left join Roles sr on sr.Role_ID=s.SenderRoleID left join Roles rr on rr.Role_ID=r.ReceiverRoleID
    where ({keys2}) and isnull(r.IsHidden,0)=0 and isnull(s.SendIsDeleted,0)=0""")

save("letters.json", merged)
save("files.json", files)
save("referrals.json", referrals)
print("selected", len(merged), "in", sum(r["etc"] == 539 for r in merged), "from", merged[-1]["date"], "to", merged[0]["date"])
print("files", len(files), "referrals", len(referrals), "letters with body", sum(len(r["body"]) > 100 for r in merged))
