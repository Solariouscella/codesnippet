Hi George, Tripavan,

Summary: The empty JPMSMS PBPX feed on 1 December (REQ25401974) happened because Odessa 5217 ran after the daily data source timeframe change. The run history shows the same risk on other days, so the issue is likely to recur unless the job runs earlier. Before we change its timing, we need to confirm that an earlier run won't bring back the missing-balance issue fixed in June. I've set out the questions below and would appreciate responses by [date].

Impact
The feed was empty, which left ProdBalPX data incomplete and affected the JPMSMS Cash Inventory Ledger report.

Root cause
The data source timeframe linked to addnewtf0001 changes daily at 07:45 New York time (currently 21:45 JST). Any run after that point extracts data for the wrong timeframe. On 1 December, misaligned dependencies meant Odessa 5217 started at 22:23 JST, 38 minutes after the cutover.

Risk of recurrence
The run history shows the job is cutting it close:

3 December: started at 21:34 JST and finished at 21:51 JST, after the cutover.
6 November: started at 21:42 JST, three minutes before the cutover.
Trend: Start times have moved later, from 17:54 JST on 25 November to 21:34 JST on 3 December. On 4 December the run took 37 minutes, against a usual 3 to 15.

Proposed fix (from Tripavan's review)

Run earlier: The required Asia data is available well before Odessa 5217 currently runs. Over the past month it has typically started between about 18:00 and 21:30 JST. Revisiting its dependencies may allow it to run at around 14:00 JST or earlier.
Extract less: The job appears to extract data that is later filtered out or unused. Reviewing the report definition may reduce runtime and remove unnecessary dependencies.

The risk to rule out
Under the June 2026 Japan Prod Bal PX enhancement (TCM 603773390), Odessa 5217 was deliberately made to wait for NY EOD data, to fix missing balances from the Odessa 3199 arrangement. Moving it earlier must not reintroduce that gap. We need to confirm that the complete balance population, including North America and Europe [region] data, would still be available.

Tripavan, could you please confirm:

fwpetl-fdwbtblstadid_ny is the last of fwp-odessa-5217's direct predecessors to complete. What data does it provide to Odessa, and is it required for the report to be complete?
Where does addnewtf0001 sit upstream of fwp-odessa-5217: in the chain leading to fwpetl-fdwbtblstadid_ny, or on a separate branch?
Would a run at around 14:00 JST still capture the full balance population the June enhancement was designed to provide?
Does the timeframe change follow New York local time, so that it moves to 20:45 JST during US daylight saving time? Runs on 24 and 28 October started after 20:45 JST, so it would help to know whether those days were affected too.

George, once we have those answers, could you please confirm:

Whether moving the run time earlier and trimming the report filtering is acceptable from the report side.
Which control you'd prefer to prevent a recurrence, for example an alert if Odessa 5217 hasn't completed before the timeframe cutover.

Regards,
Adithya
