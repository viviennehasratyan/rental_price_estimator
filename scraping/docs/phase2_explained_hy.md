# Phase 2. Scraper-ի հիմքը (site-independent core)

## 1. Ինչ ենք կառուցել և ինչու

MyRealty-ի Terms of Use-ը արգելում է automated access, իսկ estate.am-ի պայմանները դեռ պարզ չեն։ Դրա համար կառուցել ենք այն ամենը, ինչ կախված չէ կոնկրետ կայքից.

- հարցումների «քաղաքավարի» կառավարում (delay, timeout, retry, robots.txt)
- կանգառի կանոններ (403, 429, CAPTCHA, login)
- չորս handoff ֆայլերի ստեղծում guideline-ի ճշգրիտ column name-երով
- ֆայլերի structural validation
- CLI և exit code-եր (cron-ի համար)
- tests, որոնք աշխատում են առանց ինտերնետի

Ամբողջ pipeline-ը ստուգելու համար ավելացրել ենք **demo adapter**։ Այն կարդում է project-ի մեջ դրված սինթետիկ HTML էջերը և ոչ մի կայքի չի դիմում։ Երբ թույլտվություն ստանանք, կմնա գրել միայն իրական կայքի adapter-ը։

## 2. Որտեղ դնել ֆայլերը

Արխիվը բացիր ձեր ռեպոյի արմատում. կստացվի `rental_price_estimator/scraping/` պանակը։ Մնացած թիմի կոդը (PostgreSQL, ML) ապրելու է իր առանձին պանակներում։ Ամբողջ կառուցվածքը նկարագրված է `README.md`-ում։

## 3. Հիմնական concept-ները

### 3.1 Separation of responsibilities

Ամեն module պատասխանատու է մեկ բանի համար.

| Module | Պատասխանատվություն |
|---|---|
| `config.py` | Կարգավորումներ environment variables-ից |
| `http_client.py` | Page retrieval, delay, retry, robots.txt, block-երի հայտնաբերում |
| `base.py` | Adapter-ի պայմանագիրը (abstract class) |
| `adapters/*.py` | Կոնկրետ կայքի URL-ները և CSS selector-ները |
| `runner.py` | Աշխատանքի հերթականությունը (orchestration) |
| `exporters.py` | CSV և JSONL ֆայլերի գրում |
| `validation.py` | Ֆայլերի structural ստուգում |
| `summary.py` | Run summary |
| `output_files.py` | Ֆայլերի անուններ, no-overwrite, lock |

Օգուտը. եթե MyRealty-ն փոխի իր դիզայնը, փոխվում է միայն `adapters/myrealty.py`-ը։ Եթե թիմը փոխի CSV-ի ձևաչափը, փոխվում է միայն `models.py`-ը և `exporters.py`-ը։

### 3.2 Abstract Base Class և Template Method

`BaseScraper`-ը abstract class է (`abc.ABC`), և ունի չորս `@abstractmethod`.

- `start_urls()`. որտեղից սկսել
- `extract_listing_urls(page)`. որոնման էջից հանել listing-ների հղումները
- `next_page_url(page)`. հաջորդ էջի հղումը
- `parse_listing(page, record)`. listing էջից լրացնել դաշտերը

Python-ը թույլ չի տալիս ստեղծել subclass-ի object, եթե այդ չորսից որևէ մեկը իրականացված չէ։ Այդպիսով յուրաքանչյուր adapter ստիպված է կատարել պայմանագիրը։

Այդ մեթոդները կանչում է `runner.py`-ը՝ միշտ նույն հերթականությամբ։ Սա **Template Method** pattern-ն է. ընդհանուր ալգորիթմը մեկ տեղում է, իսկ փոփոխվող քայլերը subclass-երում։ Նոր կայք ավելացնելու համար գրում ես մեկ նոր subclass և ուրիշ ոչինչ չես փոխում։

### 3.3 Dependency injection և Protocol

`Fetcher`-ը `typing.Protocol` է. դա ցանկացած object է, որն ունի `fetch(url)` և `is_allowed(url)` մեթոդներ։ Runner-ը չգիտի, թե ով է իրականում էջերը բերում.

- իրական կայքի համար՝ `PoliteHttpClient`-ը
- demo-ի համար՝ `LocalSiteFetcher`-ը, որը կարդում է ֆայլեր դիսկից
- tests-ում՝ `ScriptedFetcher`-ը, որը կարող է «ձևացնել» 403 կամ timeout

Նույն պատճառով `PoliteHttpClient`-ը ընդունում է `sleep` և `monotonic` ֆունկցիաները դրսից։ Tests-ում դրանք փոխարինում ենք կեղծ ժամացույցով, և 3 վայրկյանի delay-ը ստուգվում է ակնթարթորեն։

### 3.4 Politeness. ինչպես չծանրաբեռնել կայքը

- **Delay + jitter.** Երկու request-ի միջև առնվազն 3 վայրկյան, գումարած պատահական 0–1 վայրկյան։ 2 վայրկյանից պակաս delay settings-ը ընդհանրապես չի ընդունում։
- **Timeout.** 20 վայրկյան։ Առանց timeout-ի `requests`-ը կարող է հավերժ սպասել։
- **Retry միայն ժամանակավոր խնդիրների համար.** timeout, connection error, HTTP 500/502/503/504։ Առավելագույնը 2 կրկնություն՝ 5 և 10 վայրկյան սպասելով (backoff)։
- **Մեկ request միաժամանակ.** Զուգահեռ կապեր չկան։
- **Ազնիվ User-Agent** թիմի կոնտակտով (guideline §2.5)։
- **Ամեն URL մեկ անգամ.** Եթե նույն listing-ը երևում է երկու որոնման էջում, երկրորդ անգամ այն չենք բերում։

### 3.5 Stop conditions. ինչու 403-ը երբեք չի կրկնվում

| Իրավիճակ | Reason | Ինչ է կատարվում |
|---|---|---|
| HTTP 403 | `blocked_403` | Run-ը կանգնում է |
| HTTP 429 | `rate_limited_429` | Run-ը կանգնում է, `Retry-After`-ը գրանցվում է |
| CAPTCHA կամ challenge էջ | `captcha_detected` | Run-ը կանգնում է |
| Login էջ կամ HTTP 401 | `login_required` | Run-ը կանգնում է |
| robots.txt-ը արգելում է | `robots_disallowed` | Run-ը կանգնում է |
| 5 անընդմեջ ձախողում | `too_many_failures` | Run-ը կանգնում է |

403-ը կամ CAPTCHA-ն կայքի հստակ ազդանշանն է, որ մեզ չեն ուզում։ Կրկնելը կլիներ bypass-ի փորձ, որը guideline §2-ը արգելում է։ Կանգնելուց հետո էլ scraper-ը գրում է բոլոր չորս ֆայլերը, և run summary-ում երևում է կանգառի պատճառը։

**Հետաքրքիր գտածո ներկայացման համար.** Investigation-ի ժամանակ պարզվեց, որ MyRealty-ի **սովորական** էջում կա commented-out reCAPTCHA script, իսկ estate.am-ի սովորական էջում՝ Cloudflare-ի `challenge-platform` script։ Եթե CAPTCHA-ն որոնեինք բառով, scraper-ը կկանգներ ամեն սովորական էջի վրա։ Դրա համար ստուգում ենք միայն ամբողջ `<title>`-ը («Just a moment...») և Cloudflare-ի `cf-mitigated: challenge` header-ը։ Այս երկու դեպքն էլ test-ով ծածկված է։

### 3.6 robots.txt (RFC 9309)

Կանոնները կարդում և ստուգում է `http_client.py`-ի `RobotsRules` class-ը. ամենաերկար համընկնող կանոնն է կիրառվում, հավասարության դեպքում՝ `Allow`-ը, իսկ տողերի հերթականությունը նշանակություն չունի։ Python-ի `urllib.robotparser`-ը այլևս չենք օգտագործում (թարմացում, 2026-12-02). Python 3.11-ում և 3.12-ում այն կիրառում է առաջին համընկնող կանոնը, ուստի `Allow: /`-ից հետո գրված `Disallow` տողերը անտեսվում էին։ Ստանդարտի համաձայն.
- robots.txt-ը չկա (HTTP 4xx). սահմանափակումներ չկան
- robots.txt-ը անհասանելի է (5xx). ամեն ինչ համարվում է արգելված, run-ը կանգնում է

estate.am-ի `Content-Signal:` տողերը parser-ը անտեսում է, և դա չի խանգարում կանոնների ընթերցմանը։

### 3.7 Access gate

Ամեն adapter ունի `access_approved` և `access_reference`։ MyRealty-ի մոտ `access_approved = False` է, ուստի `python main.py --source myrealty`-ը ավարտվում է exit code 4-ով, **նախքան որևէ request ուղարկելը**։ Սա test-ով ստուգված է. test-ը ձախողվում է, եթե նույնիսկ fetcher ստեղծվի։ Այդպես guideline §2-ի կանոնը ապրում է կոդի մեջ, ոչ միայն փաստաթղթում։

### 3.8 Lossless extraction. ոչինչ չհորինել

| Կայքում | Արդյունք | Ինչու |
|---|---|---|
| `1,420` | `1420` | Հազարների բաժանարար, երկիմաստ չէ |
| `41,5` | `null` + warning | Տասնորդական ստորակե՞տ, թե՞ բաժանարար. չենք գուշակում |
| `4+` | `null` + warning | «4+»-ը թիվ չէ |
| `10/10` | `floor = 10`, `total_floors = 10` | Մեկ իմաստ ունի |
| `Նկուղ/5` | `null` + warning | Նկուղը թիվ չէ |
| `$` | `USD` | Միանշանակ նշան |
| Թիվ առանց նշանի | currency = `null` | Չենք գուշակում գնի չափից |

Երբ արժեքը չի կարդացվում, original տեքստը պահվում է `source_specific`-ում (օրինակ՝ `"rooms_text": "4+"`), իսկ warning-ը՝ `parse_warnings`-ում։ Այդպիսի record-ը ստանում է `retrieval_status = partial`։

`record.warn()` և `record.note()` տարբեր են։ `warn`-ը խնդիր է, և record-ը դառնում է `partial`։ `note`-ը միտումնավոր փոփոխություն է, օրինակ հեռախոսահամարի փոխարինումը `[PHONE]`-ով, և record-ը մնում է `success`։

### 3.9 Export ձևաչափերը

- **CSV quoting.** `csv.QUOTE_MINIMAL`-ը չակերտների մեջ է առնում ստորակետ, չակերտ կամ նոր տող պարունակող դաշտերը։ Description-ը, որում կա `"եվրովերանորոգված"` և նոր տող, մնում է մեկ դաշտ մեկ տողում։
- **UTF-8 BOM (`utf-8-sig`).** Mac-ի Excel-ը առանց BOM-ի հայերենը աղավաղում է, իսկ guideline §11-ը պահանջում է, որ CSV-ն «ճիշտ բացվի»։ pandas-ը BOM-ը ճանաչում է ինքնաբերաբար, և դա test-ով ստուգված է։
- **Բազմակի արժեքներ CSV-ում.** `Վերելակ|Պատշգամբ`։ Արժեքի մեջ եղած `|`-ը գրվում է `\|`, իսկ `\`-ը՝ `\\`։ `split_multi()`-ը միշտ վերականգնում է original ցուցակը։
- **JSONL.** Մեկ JSON object մեկ տողում, nested կառուցվածքով (`property`, `price`, `images`), `ensure_ascii=False`, որպեսզի հայերենը մնա ընթեռնելի։
- **`null` և `[]`.** `amenities: null`-ը նշանակում է, որ էջում amenities բաժին չկա, իսկ `[]`-ը՝ որ բաժինը կա, բայց դատարկ է։
- **Atomic write.** Ֆայլը նախ գրվում է `.tmp` անունով, հետո `os.replace`-ով վերանվանվում։ Եթե ծրագիրը ընկնի գրելու կեսին, կիսատ ֆայլ չի մնա։

### 3.10 No-overwrite, lock file և exit codes

- Եթե այսօրվա ֆայլերն արդեն կան, run-ը մերժվում է (exit 2) և ոչինչ չի վերագրանցում։
- `output/<source>/.lock` ֆայլը ստեղծվում է `os.O_EXCL`-ով, որը ատոմար գործողություն է. երկու process միաժամանակ փորձելու դեպքում միայն մեկը կհաջողի։ Դա պաշտպանում է cron-ի overlapping run-երից (exit 3)։
- Exit code-երով cron-ը և script-երը հասկանում են, թե ինչ պատահեց, առանց log կարդալու։

### 3.11 Encoding-ի թակարդ

Եթե server-ը `Content-Type`-ում charset չի նշում, `requests`-ը HTML-ի համար ենթադրում է ISO-8859-1, և «Վարձ»-ը դառնում է «Õ...Õ¡Ö...»-ի նման անընթեռնելի նշաններ։ `PoliteHttpClient`-ը այդ դեպքում պարտադրում է UTF-8։ Սա նույնպես test ունի։

## 4. Տեղադրում և գործարկում (macOS)

```bash
cd ~/path/to/rental_price_estimator/scraping
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

`.env`-ում `USER_AGENT`-ի մեջ գրիր թիմի իրական email-ը։

```bash
python main.py --list-sources
python main.py --source demo
python main.py --source demo --limit 2      # հենց այսօր կմերժվի (exit 2). նախ ջնջիր output/demo-ն
python main.py --source myrealty --limit 10  # exit 4. access gate
pytest
```

VS Code-ում ընտրիր interpreter-ը. `Cmd+Shift+P` → «Python: Select Interpreter» → `.venv`։

## 5. Ինչ արդյունք սպասել

`python main.py --source demo`.

```
INFO     scraper.runner: Run started: source=demo limit=10 max_pages=5
INFO     scraper.runner: Run finished (completed): 5 listing rows, 1 error rows, files in .../output/demo
Exit code 0. Developer log: .../logs/demo_2026-12-02.log
```

`output/demo/`-ում կլինեն չորս ֆայլ.
- **listings CSV**. 5 տող. `1001`, `1002`, `1005`-ը `success` են, `1003`-ը `partial` է (`4+`, `41,5`, `Նկուղ/5`), իսկ `1004`-ը `failed` է, քանի որ էջը գոյություն չունի
- **JSONL**. նույն 5 record-ը nested ձևով
- **errors CSV**. մեկ տող՝ `fetch`, `404`, `HTTP_404`
- **run summary**. հաշվարկներ, field coverage, validation-ի 9 ստուգում (բոլորը `pass`)

`1001`-ի description-ում հեռախոսահամարը և email-ը փոխարինված են `[PHONE]`-ով և `[EMAIL]`-ով։

`pytest`-ը պետք է ցույց տա `67 passed`։

## 6. Ինչպես test և debug անել

- `pytest -x`. կանգնել առաջին ձախողված test-ի վրա
- `pytest -k robots -v`. միայն robots.txt-ի test-երը, մանրամասն
- `python main.py --source demo --verbose`. DEBUG հաղորդագրությունները terminal-ում
- `logs/demo_<date>.log`. ամեն request, retry և stack trace
- Կոդի մեջ `breakpoint()` դնելով կարող ես կանգնեցնել ծրագիրը և նայել փոփոխականները (VS Code-ում՝ debugger-ով)
- CSV-ն բացիր Excel-ով կամ Numbers-ով և ստուգիր, որ հայերենը ճիշտ է երևում
- pandas-ով ստուգում.
  ```python
  import pandas as pd
  df = pd.read_csv("output/demo/listings_demo_2026-12-02.csv", dtype=str)
  df[["external_id", "retrieval_status", "price_amount", "currency"]]
  ```

## 7. Սահմանափակումներ և չստուգված ենթադրություններ

- Իրական կայքի adapter դեռ չկա. MyRealty-ն սպասում է թույլտվության, estate.am-ի ToS-ը դեռ չի գտնվել։
- CAPTCHA-ի հայտնաբերումը ճանաչում է հայտնի challenge էջերը (Cloudflare-ի header, «Just a moment...» վերնագիր)։ Այլ տեսակի CAPTCHA-ի համար adapter-ը կարող է լրացուցիչ ստուգում ավելացնել։
- Հեռախոսահամարի regex-ը նախատեսված է հայկական ձևաչափերի համար (`+374`, `0XX`)։ Օտարերկրյա համարները կարող են բաց թողնվել։
- `retry` և `delay` արժեքները իմ ընտրությունն են. guideline-ը պահանջում է միայն «conservative» մոտեցում։
- Guideline-ի 8 բաց հարցերի որոշումը team lead-ը թողեց scraping բաղադրիչին։ Վերջնական որոշումները գրված են `README.md`-ում («Decisions on open guideline questions»)։
- Ժամանակային գոտին `Asia/Yerevan` է. ֆայլի անվան ամսաթիվը Երևանի ժամով է։

## 8. Հնարավոր հարցեր ներկայացման ժամանակ

**Ինչու՞ MyRealty-ից չսկսեցիք։** Investigation-ը ցույց տվեց, որ robots.txt-ը թույլ է տալիս, բայց Terms of Use-ը արգելում է automated access։ robots.txt-ը տեխնիկական կանոն է, ToS-ը՝ պայմանագիր։ Մեր guideline-ը պահանջում է կանգնել և թույլտվություն խնդրել, ինչը և արեցինք։ Կոդում access gate-ը նույն կանոնը պարտադրում է ավտոմատ կերպով։

**Ինչու՞ Playwright չեք օգտագործում։** Ստուգված էջերը server-rendered են, և տվյալները կան սկզբնական HTML-ում։ Browser-ը ավելի ծանր է և ավելի մեծ բեռ է տալիս կայքին։ Մենք այն կօգտագործենք միայն այն դեպքում, եթե կայքը JavaScript-ով բեռնի տվյալները։

**Ինչպե՞ս եք ապահովում, որ տվյալները չեք «մաքրում»։** Բոլոր տեքստերը պահվում են ցուցադրված տեսքով։ Թվերը կարդացվում են միայն lossless ձևով, իսկ երկիմաստ դեպքերում դաշտը մնում է `null`, original տեքստը պահվում է `source_specific`-ում, և ավելանում է warning։

**Ի՞նչ կլինի, եթե կայքը փոխի դիզայնը։** Parser-ի exception-ը կանգնեցնում է միայն տվյալ listing-ը. այն դառնում է `failed`, գրանցվում է errors ֆայլում, և run-ը շարունակվում է։ Field coverage-ը run summary-ում ցույց կտա, թե որ դաշտերն են հանկարծ դատարկվել։

**Ինչպե՞ս եք test անում առանց կայքը ծանրաբեռնելու։** Dependency injection-ի միջոցով։ Tests-ը օգտագործում են կեղծ session և ժամացույց, իսկ adapter-ների test-երը աշխատում են պահված HTML fixture-ների վրա։ 67 test-ից ոչ մեկը ինտերնետ չի օգտագործում։

**Ինչու՞ BOM։** Guideline-ը պահանջում է, որ CSV-ն ճիշտ բացվի և պահպանի հայերենը։ Excel-ը առանց BOM-ի UTF-8-ը չի ճանաչում, իսկ pandas-ը երկու դեպքում էլ ճիշտ է կարդում։

## 9. Հաջորդ քայլը

1. Ուղարկել թույլտվության նամակները MyRealty-ին և estate.am-ին։
2. Downstream թիմին տալ demo-ի output ֆայլերը, որ նրանք սկսեն իրենց loader-ը գրել նույն ձևաչափով։
3. Թույլատրված կայքի համար՝ ձեռքով պահել 3–5 էջ, գրել adapter-ը fixture-ների վրա, ապա կատարել 10 listing-անոց փորձնական run։
4. Phase 6. cron-ով շաբաթական run, միայն այն կայքերի համար, որոնց թույլտվությունը կրկնվող հավաքագրում է թույլ տալիս։ estate.am-ի թույլտվությունը մեկանգամյա էր և արդեն օգտագործվել է 2026-12-02-ին, ուստի estate.am-ը cron-ում չի լինի (թարմացում, 2026-12-02)։
