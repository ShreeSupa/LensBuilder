# Lens Builder

Collects the report emails the accounting system sends (for example Yardi's scheduler from cdr@yardi.com), stores every attachment, files it by property and month, converts CSV/XLSX/XLS to PDF, and merges each property's month into one report PDF with a cover, table of contents and page numbers.

## Install
    bench get-app <repo> && bench --site SITE install-app lens_builder

## Set up a client
1. Lens Client: name, sender addresses (one per line), letterhead, cover text, page footer.
2. Properties with their report package, by hand or from a spreadsheet:
   bench --site SITE execute lens_builder.setup.import_properties --kwargs "{'client':'Cohen Commercial','path':'/path/property_wise_reports.xlsx'}"
3. Email: add an incoming Email Account for the mailbox the reports go to. Each received email from a listed sender is picked up.

## How it runs
- A File attached to a received Communication queues `intake.process_communication` (worker).
- Every 5 minutes `tasks.run_pipeline` catches anything missed, retries unmatched files and builds complete runs.
- Zips are unpacked. Each file becomes a Lens Inbound File with property, report type and month.
- A Lens Report Run per property and month collects the newest file per report; when nothing required is missing it builds itself.

## Test without a mailbox
    bench --site SITE execute lens_builder.simulate.simulate_yardi_email --kwargs "{'paths':'/path/reports.zip'}"
    bench --site SITE run-tests --app lens_builder
