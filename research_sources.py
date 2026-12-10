"""Fetch real fitness evidence from PubMed (NCBI E-utilities); never fabricate citations."""
import json, os, re, time
import requests

BASE="https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
HEADERS={"User-Agent":"FitFuelEducationalBot/1.0 (fitness evidence research)"}

def clean(s):
    return re.sub(r"\\s+"," ",str(s or "")).strip()

def conclusion_of(abstract, tail_chars=420):
    """The paper's own conclusion sentence(s), verbatim, or "" when it has none.

    Structured abstracts label it CONCLUSIONS. An unstructured abstract puts the
    conclusion last, so the closing sentences are the honest fallback: returning
    nothing for those papers refused every script that cited one.
    """
    text = clean(abstract)
    for name in ("CONCLUSIONS:", "CONCLUSION:", "INTERPRETATION:"):
        index = text.upper().rfind(name)
        if index != -1:
            return text[index + len(name):].strip()
    if not text:
        return ""
    if len(text) <= tail_chars:
        return text
    tail = text[-tail_chars:]
    cut = tail.find(". ")
    return tail[cut + 2:].strip() if cut != -1 else tail.strip()


def with_conclusion(abstract, limit=1800):
    """Keep the paper's own conclusion when the abstract has to be cut.

    A blind cut at 1800 characters dropped the one sentence that says what the
    paper found. The starch review ends "Sufficient evidence was not found to
    suggest how these structural factors influence appetite"; the writer never
    saw that, and staged an episode titled Why Whole Starches Control Your
    Hunger. The head keeps the design, the conclusion keeps the claim honest.
    """
    text = clean(abstract)
    if len(text) <= limit:
        return text
    marker = -1
    for name in ("CONCLUSIONS:", "CONCLUSION:", "INTERPRETATION:"):
        marker = text.upper().rfind(name)
        if marker != -1:
            break
    tail = text[marker:] if marker != -1 else text[-600:]
    head = text[: max(0, limit - len(tail) - 6)]
    return head + " [...] " + tail

def fetch_pubmed(topic, limit=5):
    """Search PubMed and return verified PMID/title/year/DOI/abstract records."""
    if not topic: return []
    try:
        q=requests.get(BASE+"/esearch.fcgi",params={
            "db":"pubmed","term":topic+" AND (review[pt] OR randomized controlled trial[pt] OR meta-analysis[pt])",
            "retmax":limit,"sort":"relevance","retmode":"json"
        },headers=HEADERS,timeout=20)
        q.raise_for_status(); ids=q.json().get("esearchresult",{}).get("idlist",[])
        if not ids:
            q=requests.get(BASE+"/esearch.fcgi",params={"db":"pubmed","term":topic,"retmax":limit,"sort":"relevance","retmode":"json"},headers=HEADERS,timeout=20)
            q.raise_for_status(); ids=q.json().get("esearchresult",{}).get("idlist",[])
        if not ids:return []
        r=requests.get(BASE+"/efetch.fcgi",params={"db":"pubmed","id":",".join(ids),"retmode":"xml"},headers=HEADERS,timeout=30)
        r.raise_for_status()
        import xml.etree.ElementTree as ET
        root=ET.fromstring(r.text); out=[]
        for article in root.findall(".//PubmedArticle"):
            pmid=clean(article.findtext(".//PMID"))
            title=clean("".join(article.find(".//ArticleTitle").itertext())) if article.find(".//ArticleTitle") is not None else ""
            journal=clean(article.findtext(".//Journal/Title"))
            year=clean(article.findtext(".//PubDate/Year") or article.findtext(".//PubDate/MedlineDate"))[:4]
            abstract=" ".join(clean("".join(x.itertext())) for x in article.findall(".//Abstract/AbstractText"))
            doi=""
            for aid in article.findall(".//ArticleId"):
                if aid.attrib.get("IdType")=="doi":doi=clean(aid.text);break
            if pmid and title:
                out.append({"pmid":pmid,"title":title,"journal":journal,"year":year,"doi":doi,"abstract":with_conclusion(abstract),
                  "url":"https://pubmed.ncbi.nlm.nih.gov/"+pmid+"/"})
        return out
    except Exception as exc:
        print("[research] PubMed unavailable:",str(exc)[:180])
        return []

def fetch_by_pmids(pmids, limit=5):
    """Verified records for PMIDs we already chose, in the order given.

    A comparison pair names its papers in comparison_topics.json, so the research
    step fetches those exact records instead of searching and hoping.
    """
    wanted = [str(p).strip() for p in pmids or [] if str(p).strip()][:limit]
    if not wanted:
        return []
    try:
        r = requests.get(BASE + "/efetch.fcgi", params={"db": "pubmed", "id": ",".join(wanted), "retmode": "xml"}, headers=HEADERS, timeout=30)
        r.raise_for_status()
        import xml.etree.ElementTree as ET
        root = ET.fromstring(r.text)
        found = {}
        for article in root.findall(".//PubmedArticle"):
            pmid = clean(article.findtext(".//PMID"))
            title = clean("".join(article.find(".//ArticleTitle").itertext())) if article.find(".//ArticleTitle") is not None else ""
            journal = clean(article.findtext(".//Journal/Title"))
            year = clean(article.findtext(".//PubDate/Year") or article.findtext(".//PubDate/MedlineDate"))[:4]
            abstract = " ".join(clean("".join(x.itertext())) for x in article.findall(".//Abstract/AbstractText"))
            doi = ""
            for aid in article.findall(".//ArticleId"):
                if aid.attrib.get("IdType") == "doi":
                    doi = clean(aid.text)
                    break
            if pmid and title:
                found[pmid] = {"pmid": pmid, "title": title, "journal": journal, "year": year, "doi": doi,
                               "abstract": with_conclusion(abstract), "url": "https://pubmed.ncbi.nlm.nih.gov/" + pmid + "/"}
        return [found[pmid] for pmid in wanted if pmid in found]
    except Exception as exc:
        print("[research] PubMed fetch by PMID failed:", str(exc)[:180])
        return []


def queries_for_topic(topic):
    """Every evidence query the angle points at, in priority order.

    An angle line names several domains at once ("training, recovery,
    genetics"), and taking only the first match handed the writer papers from
    one domain that did not support the episode it then wrote. Ask each matched
    domain instead and let research_for_topic merge the records.
    """
    text=str(topic).lower()
    queries=[]
    # A requested alcohol episode must search alcohol. The brief carries the
    # words "muscle" and "training" too, so without this branch the first query
    # was a generic resistance-training one and the episode was written on
    # papers that say nothing about alcohol (2026-12-10 staging run).
    if "alcohol" in text or "drinking" in text or "ethanol" in text or "dry weeks" in text:
        # PubMed ANDs every word, so a long query returns nothing at all.
        queries.append("alcohol muscle protein synthesis")
    if "muscle" in text or "strength" in text or "hypertrophy" in text:
        queries.append("resistance training muscle hypertrophy systematic review")
    if "fat-loss" in text or "fat loss" in text:
        queries.append("energy restriction weight loss adults systematic review")
    if "hunger" in text or "nutrition" in text or "supplement" in text:
        queries.append("dietary protein satiety appetite systematic review")
    if "technique" in text or "exercise" in text or "training" in text:
        queries.append("resistance exercise training technique systematic review")
    if "recovery" in text or "training-performance" in text:
        queries.append("sleep recovery exercise performance systematic review")
    if "food" in text or "meal" in text:
        queries.append("dietary protein nutrition healthy diet systematic review")
    if not queries:
        queries.append("exercise nutrition physical activity systematic review")
    return queries[:3]


def save_papers(papers):
    """Persist the records this run retrieved, for the citation checks downstream.

    Every citation the writer makes is checked against this file, so whichever
    path fetched the papers has to write it. Comparisons fetch their pair by
    PMID and never went through research_for_topic, which left the file holding
    the previous run's papers and made every legitimate citation look invented.
    """
    os.makedirs("output", exist_ok=True)
    with open("output/research_sources.json", "w", encoding="utf-8") as f:
        json.dump(papers, f, ensure_ascii=False, indent=2)
    return papers


def mentions_subject(paper, terms):
    """Whether this paper's title or abstract uses any of the subject's words."""
    text = (str(paper.get("title") or "") + " " + str(paper.get("abstract") or "")).lower()
    return any(str(term).lower() in text for term in terms)


def subject_queries(terms):
    """Search queries for a requested subject, narrowest first.

    A requested episode names one subject. PubMed ANDs every word of a query, so
    the prose brief turned into a string of keywords ("alcohol weeks drinking
    destroy muscle training") returned nothing, and three staging runs died with
    nothing to cite (2026-12-10). The first distinctive word names the subject;
    the queries below stay on it and get wider, so an empty narrow query widens
    instead of ending the run.
    """
    term = str((terms or [""])[0]).strip().lower()
    if not term:
        return []
    return [
        f"{term} muscle protein synthesis",
        f"{term} resistance training strength",
        f"{term} muscle mass",
    ]


def research_for_topic(topic, limit=5, require=None, first_query_only=False, queries=None):
    """Papers for an angle, optionally only those that name the subject.

    A requested episode must be built on papers about its own subject. The
    alcohol search returned a cocaine self-administration study in rats and two
    generic training reviews, and the writer then produced generic training
    lines for an alcohol episode (2026-12-10). require drops any paper that never
    mentions the subject, and first_query_only stops the generic queries from
    topping the pool up.
    """
    queries=list(queries) if queries else queries_for_topic(topic)
    if first_query_only and not queries:
        queries=queries_for_topic(topic)[:1]
    papers=[]; seen=set()
    for query in queries:
        for paper in fetch_pubmed(query,limit):
            pmid=str(paper.get("pmid") or "")
            if not pmid or pmid in seen:continue
            if require and not mentions_subject(paper, require):
                print(f"[research] skipped {pmid}: does not mention {', '.join(require)}")
                continue
            seen.add(pmid); papers.append(paper)
        if len(papers)>=limit:break
    papers=papers[:limit]
    save_papers(papers)
    print(f"[research] Retrieved {len(papers)} PubMed records for: {topic}")
    return papers

def references_block(papers):
    if not papers:return ""
    lines=["","\nSCIENTIFIC REFERENCES (PubMed):"]
    for i,p in enumerate(papers,1):
        citation=f"{i}. {p.get('title','')} ({p.get('journal','')}, {p.get('year','')}). PMID: {p['pmid']}."
        if p.get("doi"):citation+=" DOI: "+p["doi"]+"."
        citation+=" "+p["url"]
        lines.append(citation)
    return "\n".join(lines)
