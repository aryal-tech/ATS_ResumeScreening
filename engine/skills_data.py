"""Skills taxonomy.

One skill per line:  Canonical | category | alias, alias, ... | implies, implies, ...

* The canonical name is always an alias too (matching is case-insensitive).
* "implies" lists broader skills that the skill gives partial evidence for
  (PostgreSQL implies SQL, Django implies Python). The scorer gives partial credit
  for an implied skill and says so in the explanation.
* Ambiguous short words (Go, R, C, Spring, Express) only match their explicit forms.
"""

TAXONOMY = r"""
# --- Programming languages
Python|Programming|python3|
Java|Programming|core java, java se, java ee, j2ee|
JavaScript|Programming|javascript, js, ecmascript, es6|
TypeScript|Programming|typescript, ts|JavaScript
C++|Programming|c++, cpp, cplusplus|
C#|Programming|c#, csharp, c sharp|
C|Programming|c programming, c language, ansi c, embedded c|
Go|Programming|golang, go lang, go programming|
Rust|Programming|rust lang, rustlang, rust programming|
PHP|Programming|php7, php8|
Ruby|Programming|ruby|
Kotlin|Programming|kotlin|
Swift|Programming|=Swift, swiftui, swift programming|
Dart|Programming|dart|
Scala|Programming|scala|
R|Programming|r programming, r language, rstudio, tidyverse, ggplot2|
MATLAB|Programming|matlab, simulink|
Perl|Programming|perl|
Bash|Programming|bash, shell scripting, shell script, unix shell|Linux
PowerShell|Programming|powershell|
SQL|Data|sql, structured query language, t-sql, tsql, pl/sql, plsql|
VBA|Programming|vba, excel macros, macros|Microsoft Excel
Solidity|Programming|solidity|Blockchain
# --- Web front end
HTML|Frontend|html, html5|
CSS|Frontend|css, css3, scss, sass|
React|Frontend|react, reactjs, react.js, react js, react hooks, redux|JavaScript
Next.js|Frontend|next.js, nextjs, next js|React
Angular|Frontend|angular, angularjs, angular.js|TypeScript
Vue.js|Frontend|vue, vuejs, vue.js, nuxt, nuxt.js|JavaScript
Svelte|Frontend|svelte, sveltekit|JavaScript
jQuery|Frontend|jquery|JavaScript
Tailwind CSS|Frontend|tailwind, tailwindcss, tailwind css|CSS
Bootstrap|Frontend|bootstrap|CSS
Webpack|Frontend|webpack, vite|JavaScript
# --- Back end
Node.js|Backend|node.js, nodejs, node js|JavaScript
Express.js|Backend|express.js, expressjs, express js|Node.js
NestJS|Backend|nestjs, nest.js|Node.js
Django|Backend|django, django rest framework, drf|Python
Flask|Backend|flask|Python
FastAPI|Backend|fastapi|Python
Spring Boot|Backend|spring boot, springboot, spring framework, spring mvc|Java
Hibernate|Backend|hibernate, jpa|Java
ASP.NET|Backend|asp.net, asp.net core, .net core, dotnet core|C#
.NET|Backend|.net, dotnet, .net framework|
Laravel|Backend|laravel|PHP
CodeIgniter|Backend|codeigniter|PHP
WordPress|Backend|wordpress, woocommerce|PHP
Ruby on Rails|Backend|ruby on rails, ror|Ruby
REST APIs|Backend|rest api, rest apis, restful, restful api, restful apis, rest services, =REST|
GraphQL|Backend|graphql, graph ql, apollo|
gRPC|Backend|grpc|
Microservices|Backend|microservices, micro services, micro-services, microservice architecture|
WebSockets|Backend|websocket, websockets, socket.io|
# --- Mobile
Android|Mobile|android, android sdk, android studio|
iOS|Mobile|ios, xcode|
Flutter|Mobile|flutter|Dart
React Native|Mobile|react native, react-native|React
Jetpack Compose|Mobile|jetpack compose|Android
# --- Databases
PostgreSQL|Data|postgresql, postgres, psql|SQL
MySQL|Data|mysql, mariadb|SQL
Microsoft SQL Server|Data|sql server, mssql, ms sql, microsoft sql server|SQL
Oracle Database|Data|oracle database, oracle db, oracle 11g, oracle 12c, oracle 19c|SQL
SQLite|Data|sqlite|SQL
MongoDB|Data|mongodb, mongo db, mongoose|NoSQL
Redis|Data|redis|NoSQL
Cassandra|Data|cassandra|NoSQL
DynamoDB|Data|dynamodb|NoSQL
Firebase|Data|firebase, firestore|NoSQL
Elasticsearch|Data|elasticsearch, elastic search, opensearch, elk stack|
NoSQL|Data|nosql, no-sql|
# --- Cloud & DevOps
AWS|Cloud|aws, amazon web services, ec2, s3, aws lambda, cloudformation|Cloud Computing
Microsoft Azure|Cloud|azure, microsoft azure, azure devops|Cloud Computing
Google Cloud|Cloud|gcp, google cloud, google cloud platform, bigquery|Cloud Computing
Cloud Computing|Cloud|cloud computing, cloud infrastructure, cloud services|
Docker|DevOps|docker, docker compose, docker-compose, containerization, containers|
Kubernetes|DevOps|kubernetes, k8s, helm, eks, aks, gke|Docker
Terraform|DevOps|terraform, infrastructure as code, iac|
Ansible|DevOps|ansible|
Jenkins|DevOps|jenkins|CI/CD
GitHub Actions|DevOps|github actions|CI/CD
GitLab CI|DevOps|gitlab ci, gitlab-ci|CI/CD
CI/CD|DevOps|ci/cd, cicd, ci cd, continuous integration, continuous deployment, continuous delivery|
Linux|DevOps|linux, ubuntu, centos, red hat, rhel, debian, unix|
Nginx|DevOps|nginx, apache http server, apache server|
Git|DevOps|git, github, gitlab, bitbucket, version control|
Prometheus|DevOps|prometheus, grafana|
Networking|IT|networking, tcp/ip, dns, dhcp, lan, wan, routing and switching, ccna, ccnp|
Cybersecurity|IT|cybersecurity, cyber security, information security, infosec, penetration testing, vapt, siem, soc analyst|
IT Support|IT|it support, helpdesk, help desk, technical support, desktop support|
# --- Data & AI
Machine Learning|AI|machine learning, ml, scikit-learn, sklearn, xgboost, lightgbm|Python
Deep Learning|AI|deep learning, neural networks, cnn, rnn, lstm|Machine Learning
TensorFlow|AI|tensorflow, keras|Deep Learning
PyTorch|AI|pytorch, torch|Deep Learning
NLP|AI|nlp, natural language processing, spacy, nltk, hugging face, huggingface|Machine Learning
Computer Vision|AI|computer vision, opencv, image processing, yolo|Machine Learning
Generative AI|AI|generative ai, genai, llm, llms, large language models, langchain, retrieval augmented generation, prompt engineering|Machine Learning
Data Science|Data|data science|
Data Analysis|Data|data analysis, data analytics, analytics, exploratory data analysis, eda|
Statistics|Data|statistics, statistical analysis, hypothesis testing, regression analysis, spss, stata|
Pandas|Data|pandas, numpy|Python
Apache Spark|Data|spark, apache spark, pyspark|
Hadoop|Data|hadoop, hdfs, hive, mapreduce|
Airflow|Data|airflow, apache airflow|
ETL|Data|etl, data pipelines, data pipeline, elt, data warehousing, data warehouse|
Snowflake|Data|snowflake|SQL
Power BI|Data|power bi, powerbi, dax|Data Visualization
Tableau|Data|tableau|Data Visualization
Looker|Data|looker, looker studio, google data studio|Data Visualization
Data Visualization|Data|data visualization, data visualisation, dashboards, dashboarding, matplotlib, seaborn, plotly|
Microsoft Excel|Office|excel, ms excel, microsoft excel, advanced excel, pivot tables, vlookup, xlookup, spreadsheets|
Google Sheets|Office|google sheets|
Microsoft Office|Office|ms office, microsoft office, ms word, microsoft word, powerpoint, ms powerpoint, ms outlook, office 365, microsoft 365|
# --- Testing & QA
Software Testing|QA|software testing, manual testing, qa testing, quality assurance, test cases, test plans, regression testing, uat|
Test Automation|QA|test automation, automation testing, automated testing|Software Testing
Selenium|QA|selenium, selenium webdriver|Test Automation
Cypress|QA|cypress, playwright|Test Automation
JUnit|QA|junit, testng, mockito|Software Testing
Pytest|QA|pytest, unittest|Software Testing
Jest|QA|jest, mocha, jasmine|Software Testing
Postman|QA|postman, api testing|Software Testing
JMeter|QA|jmeter, load testing, performance testing|Software Testing
# --- Practices & product
Agile|Practice|agile, agile methodology, scrum, kanban, sprint planning, scrum master|
Jira|Practice|jira, confluence|
System Design|Practice|system design, software architecture, design patterns, distributed systems|
Object-Oriented Programming|Practice|oop, oops, object oriented programming, object-oriented programming, object oriented design|
Data Structures and Algorithms|Practice|data structures, algorithms, dsa|
Project Management|Management|project management, project manager, pmp, prince2, project planning|
Product Management|Management|product management, product manager, product roadmap, product owner|
Business Analysis|Management|business analysis, business analyst, requirements gathering, brd, frd|
Stakeholder Management|Management|stakeholder management, stakeholder engagement|
Team Leadership|Management|team leadership, team lead, people management, led a team, managed a team, team management|
Operations Management|Management|operations management, operations manager, business operations|
Strategic Planning|Management|strategic planning, strategy development, business strategy|
Change Management|Management|change management|
Risk Management|Management|risk management, risk assessment, enterprise risk management|
# --- Design
UI/UX Design|Design|ui/ux, ui ux, ux design, ui design, user experience, user interface design, user research, wireframing, prototyping, usability testing|
Figma|Design|figma|UI/UX Design
Adobe XD|Design|adobe xd|UI/UX Design
Adobe Photoshop|Design|photoshop, adobe photoshop|Graphic Design
Adobe Illustrator|Design|illustrator, adobe illustrator|Graphic Design
Adobe InDesign|Design|indesign, adobe indesign|Graphic Design
Adobe Premiere Pro|Design|premiere pro, adobe premiere, final cut pro, video editing|
After Effects|Design|after effects, motion graphics|
Canva|Design|canva|Graphic Design
Graphic Design|Design|graphic design, graphic designer, visual design, branding|
3D Modelling|Design|blender, 3ds max, autodesk maya, 3d modelling, 3d modeling|
# --- Marketing & sales
Digital Marketing|Marketing|digital marketing, online marketing, performance marketing|
SEO|Marketing|seo, search engine optimization, search engine optimisation, on-page seo, off-page seo|Digital Marketing
SEM|Marketing|=SEM, google ads, google adwords, ppc, pay per click|Digital Marketing
Social Media Marketing|Marketing|social media marketing, smm, social media management, facebook ads, meta ads, instagram marketing, tiktok marketing|Digital Marketing
Content Marketing|Marketing|content marketing, content strategy, content writing, copywriting, blogging|
Email Marketing|Marketing|email marketing, mailchimp, newsletter|Digital Marketing
Google Analytics|Marketing|google analytics, ga4, google tag manager|Digital Marketing
Market Research|Marketing|market research, competitor analysis, consumer research|
Brand Management|Marketing|brand management, brand strategy|
Public Relations|Marketing|public relations, media relations|
Sales|Sales|sales, b2b sales, b2c sales, direct sales, field sales, inside sales, sales target, sales targets|
Business Development|Sales|business development, lead generation, client acquisition|Sales
Account Management|Sales|account management, key account management, client relationship management, relationship management|
CRM|Sales|crm, salesforce, hubspot, zoho crm|
Negotiation|Sales|negotiation, negotiating|
Customer Service|Service|customer service, customer support, customer care, client servicing, call center, call centre|
Retail Operations|Service|retail operations, store management, merchandising, visual merchandising|
# --- Finance & accounting (South Asia aware)
Accounting|Finance|accounting, bookkeeping, book keeping, general ledger, journal entries|
Financial Reporting|Finance|financial reporting, financial statements, balance sheet, profit and loss, p&l, month end closing|Accounting
NFRS|Finance|nfrs, nepal financial reporting standards|Financial Reporting
IFRS|Finance|ifrs, ind as, international financial reporting standards|Financial Reporting
GAAP|Finance|gaap, us gaap|Financial Reporting
Tally|Finance|tally, tally erp, tally erp 9, tally prime|Accounting
QuickBooks|Finance|quickbooks, xero, zoho books|Accounting
SAP|Finance|sap, sap fico, sap mm, sap sd, sap hana, sap erp, s/4hana|ERP
ERP|Finance|erp, oracle erp, oracle financials, microsoft dynamics, odoo|
Taxation|Finance|taxation, income tax, vat, gst, tds, tax filing, tax compliance|
Auditing|Finance|audit, auditing, internal audit, statutory audit, external audit|
Accounts Payable|Finance|accounts payable, vendor payments|Accounting
Accounts Receivable|Finance|accounts receivable, debt collection|Accounting
Payroll|Finance|payroll, payroll processing, payroll management|
Budgeting|Finance|budgeting, budget preparation, forecasting, financial planning|
Financial Analysis|Finance|financial analysis, financial modelling, financial modeling, valuation, ratio analysis|
Banking Operations|Finance|banking operations, branch operations, teller, remittance, kyc, aml, anti money laundering, trade finance, letter of credit|
Core Banking|Finance|core banking, cbs, finacle, t24, temenos, flexcube, pumori|Banking Operations
Credit Analysis|Finance|credit analysis, credit appraisal, credit risk, loan processing, loan appraisal, underwriting|
Investment Banking|Finance|investment banking, equity research, capital markets, portfolio management|
Insurance|Finance|insurance, claims processing, actuarial|
CA|Finance|chartered accountant, =CA, =ACA, =FCA, icai, ican|Accounting
ACCA|Finance|acca|Accounting
CFA|Finance|cfa|Financial Analysis
CMA|Finance|cma, cima|Accounting
# --- HR & admin
Recruitment|HR|recruitment, recruiting, talent acquisition, headhunting, candidate sourcing, onboarding|
HR Management|HR|human resources, hr management, hrm, hr operations, hr generalist, employee relations|
Performance Management|HR|performance management, performance appraisal, kpi, kpis, okr, okrs|
Training and Development|HR|training and development, l&d, learning and development, employee training|
Labour Law|HR|labour law, labor law, labour act, employment law|
HRIS|HR|hris, workday, bamboohr, successfactors|
Office Administration|Admin|office administration, front desk, receptionist, record keeping, office management|
Procurement|Operations|procurement, purchasing, sourcing, vendor management, tendering, bidding|
Supply Chain Management|Operations|supply chain, supply chain management, scm, logistics, distribution|
Inventory Management|Operations|inventory management, inventory control, stock management, warehousing, warehouse management|
Quality Control|Operations|quality control, qc, qa/qc, iso 9001, six sigma, lean manufacturing, kaizen, tqm|
Import and Export|Operations|import export, import and export, customs clearance, freight forwarding, shipping|
# --- Engineering (civil / mechanical / electrical)
AutoCAD|Engineering|autocad, auto cad, autocad civil 3d, civil 3d|
Revit|Engineering|revit, bim, building information modeling|
ETABS|Engineering|etabs, sap2000, staad pro, staad.pro, structural analysis|
Structural Design|Engineering|structural design, structural engineering, rcc design, steel design|
Estimation and Costing|Engineering|estimation, costing, quantity surveying, boq, bill of quantities, rate analysis|
Site Supervision|Engineering|site supervision, site engineer, construction management, construction supervision|
Surveying|Engineering|surveying, total station, gis, arcgis, qgis, remote sensing|
Hydropower|Engineering|hydropower, hydro power, hydrology, hydraulic design|
SolidWorks|Engineering|solidworks, catia, creo, ansys, fusion 360|
Electrical Design|Engineering|electrical design, electrical installation, power systems, switchgear, plc, scada|
Embedded Systems|Engineering|embedded systems, microcontrollers, arduino, raspberry pi, iot, internet of things|
# --- Healthcare
Patient Care|Healthcare|patient care, nursing, clinical care, bedside care|
Clinical Research|Healthcare|clinical research, clinical trials, good clinical practice|
Pharmacy|Healthcare|pharmacy, pharmacist, dispensing, pharmacovigilance|
Medical Coding|Healthcare|medical coding, icd-10, cpt coding, medical billing|
Public Health|Healthcare|public health, epidemiology, community health|
Laboratory|Healthcare|laboratory, lab technician, pathology, microbiology|
# --- Education & NGO
Teaching|Education|teaching, teacher, lecturer, instructor, tutoring, curriculum development, lesson planning|
Monitoring and Evaluation|NGO|monitoring and evaluation, m&e, meal, monitoring evaluation|
Proposal Writing|NGO|proposal writing, grant writing, donor reporting, fundraising|
Community Mobilization|NGO|community mobilization, community development, social mobilization|
# --- Languages (spoken)
English|Language|english, ielts, toefl|
Nepali|Language|nepali|
Hindi|Language|hindi|
Bengali|Language|bengali, bangla|
Urdu|Language|urdu|
Tamil|Language|tamil|
Sinhala|Language|sinhala, sinhalese|
Arabic|Language|arabic|
Japanese|Language|japanese, jlpt|
Korean|Language|korean, topik|
Chinese|Language|chinese, mandarin, hsk|
# --- Soft skills (scored lightly)
Communication|Soft|communication skills, verbal communication, written communication, presentation skills, public speaking|
Problem Solving|Soft|problem solving, problem-solving, analytical thinking, critical thinking|
Teamwork|Soft|teamwork, team player, collaboration|
Time Management|Soft|time management, multitasking, prioritization|
Blockchain|Programming|blockchain, web3, smart contracts, ethereum|
"""
