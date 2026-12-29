---
parent: How-To
nav_order: 2
---

# Cutting an ETL source over to the data platform

MIT Learn's catalog can be loaded by three pipelines: the legacy Celery ETL, the warehouse pull (`BaseWarehouseETLTask`, reading OL Data Platform views in StarRocks) and the data platform's webhook push (`POST /api/v1/webhooks/learning_resources/`). The batch loaders all three share do a full sync, so a resource missing from a batch is unpublished. Only one pipeline may write a given `(etl_source, resource_type)`, and `ETLSourceOwnership` records which one.

This is the procedure for moving a source from one owner to another, checking it, and moving it back.

## How ownership works

- One `ETLSourceOwnership` row per `(etl_source, resource_type)`, with `owner` set to `legacy`, `warehouse` or `webhook`.
- A row can also name a `shadow` pipeline (`warehouse` or `webhook`), which extracts and transforms without loading and reports what a load would have changed. See [Shadow run](#shadow-run).
- No row means `legacy`. Nothing is seeded, so every source stays on the legacy ETL until someone creates a row.
- Every pipeline stays scheduled. Each run checks ownership before it extracts anything and returns if it doesn't own the pair:
  - the legacy pipelines in `learning_resources/etl/pipelines.py` and `news_events/etl/pipelines.py` (and `get_youtube_data`, `sync_canvas_courses`, `get_ocw_data`, `ingest_canvas_course` and the content-file and transcript tasks, which have no pipeline function) log `Skipping legacy write for <source>: owned by <type>=<owner>` and make no call to the source (except that the two Canvas tasks keep reading archives for tutor problem files, below);
  - a warehouse task declares what it writes (`writes` on its `BaseWarehouseETLTask` subclass, required), and `run` returns 0 without connecting to StarRocks when the warehouse doesn't own it;
  - the learning_resources webhook rejects the whole batch with `409` and writes nothing, unless it shadows the pairs it doesn't own, and the OVS video webhook (`/api/v1/webhooks/ovs_videos/`) does the same for a video until `ovs`/`video_playlist` and `ovs`/`video` are owned by `webhook`.
- `load_courses`, `load_programs`, `load_podcasts` and `load_documents` check again as a backstop and return `[]` for a pair the caller doesn't own. Code that calls them directly (a shell session, a new pipeline) is the legacy pipeline unless it is inside `writing_as(...)`.
- `ocw_courses_etl` is checked too. It loads a course and then that course's content files, so once `ocw`/`course` is not `legacy`, the ocw-studio webhook stops loading OCW content files as well. With `ocw`/`course` still `legacy`, it skips only the content files once `ocw`/`content_file` is not.
- Content files and transcripts have keys of their own, because they cut over separately from their source's metadata: `content_file` (`import_all_*_files`, `import_content_files`, `get_content_files`, `unpublish_all_excluded_files`, `ingest_edx_run_archive` from the content_files webhook) and `transcript` (`get_youtube_transcripts`, `get_ovs_transcripts`, `get_podcast_transcripts`). They are not `LearningResourceType`s; type them into the admin form as written. For the edX archive sources (`oll`, `mitxonline`, `xpro`), flipping `course` leaves their content files on the legacy tasks.
- `ingest_canvas_course` writes the Canvas course and its content files from one archive, so it needs both `canvas`/`course` and `canvas`/`content_file` to load the course, and `sync_canvas_courses` needs both to unpublish courses whose archive is gone. So do their replacements, `SyncCanvasContentFilesTask` and `load_warehouse_content_files` for a Canvas run. Canvas tutor problem files have a key of their own, `tutor_problem_file`. They hold problem sets and their solutions, so no warehouse view carries them, and they stay `legacy` after the course and content files move: `ingest_canvas_course` then loads only the archive's tutor problem files into the run the warehouse wrote, and `sync_canvas_courses` still queues each course's newest archive for them. A course the warehouse hasn't written yet is skipped, with a warning, until its next archive or the weekly `sync_canvas_courses`, so a new course's tutor files can lag by up to a week.
- The content_files delete webhook deletes the course, so it does nothing once the source's `course` is not `legacy`.
- The news feeds (`news_events.tasks.get_*`) are keyed by feed and feed type, e.g. `mitpe_news`/`news`, `ol_events`/`events`. Their etl_source is the pipeline name in `news_events/etl/pipelines.py` without `_etl`. The per-item writers for `articles_news` (`sync_website_content_to_news` and the unpublish hook) are not checked, since Learn's own articles are not expected to move. The four external feeds each have a warehouse task (`news_events.tasks.Sync*Task`) that reads its feed's rows of `integrations__learn__news_feed_items` or `integrations__learn__event_feed_items` by their `feed_name`. Feed items have no shadow comparison, so a feed's shadow row is skipped: compare by hand, the feed's guids in `/api/v0/news_events/` against the view's. There is no QA rehearsal for them: QA has no copy of the feeds, so its daily Learn build skips both views (`qa_buildable: false` in ol-data-platform). Where a view doesn't exist in QA's StarRocks, an RC flip fails both kinds of feed on the query rather than loading an empty events feed. The platform reads the feeds once a day (04:50 UTC), so a flipped feed updates daily rather than every 3 hours, and an event announced and started between two builds never shows.

Rows are edited in Django admin at `/admin/learning_resources/etlsourceownership/`. In production that takes a staff account with the `learning_resources.change_etlsourceownership` permission. Treat a production edit like a deploy: announce it, and be ready to roll it back.

## Cut a source over as a unit

Flip every resource type the source's legacy task writes, in one sitting, unless the split is the plan. A split works at the loader (`load_programs` links a program to the courses their owner loaded and writes none when the current pipeline doesn't own the source's courses), but the two halves are then validated and rolled back separately.

| Source            | Rows to flip                 | Legacy beat entry                               | New path                                                                   |
| ----------------- | ---------------------------- | ----------------------------------------------- | -------------------------------------------------------------------------- |
| `mitxonline`      | `course`, `program`          | `update-mitxonline-courses-every-6-hours`       | warehouse (`SyncMITxOnlineCoursesTask`, then `SyncMITxOnlineProgramsTask`) |
| `xpro`            | `course`, `program`          | `update-xpro-courses-every-1-days`              | warehouse (`SyncXproCoursesTask`, then `SyncXproProgramsTask`)             |
| `ocw`             | `course`                     | none (ocw-studio webhook)                       | warehouse (`SyncOCWCoursesTask`)                                           |
| `mitpe`           | `course`, `program`          | `update-professional-ed-resources-every-1-days` | webhook (`mitpe_delivery_sensor`)                                          |
| `mit_climate`     | `document`                   | `update-mit-climate-articles-every-1-days`      | webhook (`mit_climate_delivery_sensor`)                                    |
| `oll`             | `course`                     | none                                            | webhook (`oll_delivery_sensor`)                                            |
| `podcast`         | `podcast`, `podcast_episode` | `update-podcasts`                               | warehouse (`SyncPodcastsTask`)                                             |
| `youtube`         | `video_playlist`, `video`    | `update-youtube-videos`                         | warehouse (`SyncYouTubeTask`)                                              |
| `ovs`             | `video_playlist`, `video`    | none (retired, see below)                       | webhook (`ovs_videos_discovery_sensor`)                                    |
| `see`             | `course`                     | `update_sloan_courses`                          | not built                                                                  |
| `canvas`          | `course`, `content_file`     | `sync_canvas_courses-every-1-weeks`             | warehouse (`SyncCanvasContentFilesTask`)                                   |
| `medium_mit_news` | `news`                       | `update_medium_mit_news`                        | warehouse (`SyncMediumMITNewsTask`)                                        |
| `mitpe_news`      | `news`                       | `update_mitpe_news`                             | warehouse (`SyncMITPENewsTask`)                                            |
| `ol_events`       | `events`                     | `update_ol_events`                              | warehouse (`SyncOLEventsTask`)                                             |
| `mitpe_events`    | `events`                     | `update_mitpe_events`                           | warehouse (`SyncMITPEEventsTask`)                                          |

Each of `mitpe`, `mit_climate` and `oll` is delivered by its own sensor in the data platform's `delivery` code location (`deliver_after_upstream` in `delivery/lib/scheduled_automation.py`). The sensor delivers once a day, after every integrations model the delivery asset reads has been rebuilt since the 06:00 UTC staging run, and delivers nothing on a day one of them wasn't rebuilt. These sensors are registered in production only and start stopped. The OVS and Canvas sensors start running.

OVS pushes per record through its own webhook, which writes only while `webhook` owns `ovs`/`video_playlist` and `ovs`/`video`. It was flipped in production on 2026-10-28 and in RC on 2026-11-04, and its legacy ETL (`get_ovs_data` and the `update-ovs-videos` beat entry) has since been removed. OVS can't be rolled back to `legacy`: with those rows set to anything but `webhook`, the push is refused with `409` and nothing loads OVS videos. `ovs`/`transcript` stays `legacy` (`get_ovs_transcripts`), since the push carries no transcripts.

What the OVS flip turned up applies to any source whose new path was already running before its flip:

- OVS can't be shadowed (admin refuses a shadow on its `video_playlist` and `video` rows), so the comparison was by hand: the videos the OVS public API lists with `include_in_learn=true` against `/api/v1/videos/?platform=ovs`.
- The two paths may not accept the same records. Before flipping any source, find the records the new path refuses today: legacy is covering for them, and the flip ends that. The webhook validates a payload before it checks ownership, so these show up as `400`s, not `409`s, while legacy still owns the source.
- The push didn't prune what legacy pruned. The legacy loader unpublished the OVS playlists missing from its load and the videos left in no published playlist, while the push upserted one video and added its playlist relationship (`load_ovs_video_from_webhook`), and a delete deleted that one video. An emptied playlist stayed published, and a video moved to another collection kept its old playlist. mit-learn #4225 fixed both, and `sweep_empty_ovs_playlists` (#4239) catches a playlist a failed prune left published.
- A refused push isn't retried. The data platform's `ovs_videos_discovery_sensor` keys each run on the video and its content hash and skips a key it has seen, failed runs included. Once Learn accepts the record, launch `ovs_videos_webhook_job` in Dagster for that video's partition.

Canvas moves to the warehouse with both rows at once. `SyncCanvasContentFilesTask` (daily, 15:00 UTC) writes every course in `integrations__learn__canvas_courses`, unpublishes the Canvas courses that view no longer lists (refusing more than 10% unless run with `allow_mass_unpublish=True`), and queues a `load_warehouse_content_files` for each run whose files changed. A load of a Canvas run writes its course first, so a `load_warehouse_content_files` queued on its own (from a shell, or by the `extracted_content_files/` webhook, which no platform sender uses for Canvas) loads even if Learn doesn't have the course yet. What the flip changes:

- The platform's content_files webhook still triggers `ingest_canvas_course`, which then loads only the archive's tutor problem files. No platform sender posts Canvas runs to `extracted_content_files/`: the export webhook fires before the export reaches the warehouse. Instead the platform names `integrations__learn__canvas_courses` and `integrations__learn__canvas_content_files` in `warehouse_views_rebuilt` (below) when they rebuild, so a Canvas export reaches Learn after the platform's daily Canvas load and view rebuild, not within minutes.
- Canvas tutor problem files (`TutorProblemFile`) keep loading from the archive, since `canvas`/`tutor_problem_file` stays `legacy` (see the ownership notes above).
- `content_file` can't be shadowed. Compare the view with the stored files by hand before flipping.
- `cleanup_deleted_content_files` starts deleting Canvas files unpublished for longer than `CONTENT_FILE_RETENTION_DAYS`. While the legacy ETL owns Canvas it keeps them, because `run_for_canvas_archive` reloads a run whose files are all unpublished.
- The content_files delete webhook (`/api/v1/webhooks/content_files/delete/`) checks `canvas`/`course` as the legacy pipeline, so it skips Canvas courses once the rows move. A course the courses view stops listing is unpublished at the next daily sync instead, and its files stay in Qdrant, as they do after the legacy S3 sweep.

## Before the flip

1. The new path works end to end in QA first (see [QA rehearsal](#qa-rehearsal)).
2. The platform's `integrations__learn__*` model for the source was rebuilt today. Check the asset's last materialization in Dagster. A delivery sensor waits for that rebuild, but the hand materialization that makes the first write doesn't.
3. The new path is scheduled in this environment. The warehouse beat entries (`warehouse-sync-*`) are registered only when `STARROCKS_HOST` and `STARROCKS_USER` are set and beat isn't disabled (`main/settings_celery.py`). Check for the source's entry in `settings.CELERY_BEAT_SCHEDULE` from `./manage.py shell`. A webhook source's delivery sensor is registered only in production, and you start it after the first write (see [Flip](#flip)).
4. Shadow the source as its new owner and read the report (see [Shadow run](#shadow-run)). The first run of the new owner is a full sync, and anything published in Learn but missing from its batch will be unpublished. Explain every `unpublished`, `republished` and `created` id and every entry of `field_counts` before going further. Leave the shadow on for a few days' runs if the source changes daily, so the report covers more than one day's data. A webhook source's delivery sensor stays stopped until after the flip, so materialize its asset by hand each day for this.

5. Record the published counts per resource type for the source. They're the baseline for checking the flip.

## Shadow run

A shadow run is the new pipeline's extract and transform, with the owner unchanged and nothing loaded. Where a cutover would load the batch, `load_courses`, `load_programs`, `load_documents` and `load_podcasts` compare each item with the stored resource of the same `readable_id` instead, and work out what the prune would unpublish. `SyncYouTubeTask` does the same for its playlists and videos instead of queueing a load of each playlist. It only reads the catalog, a few queries per 500 items, so it takes no row locks and holds no transaction open. Nothing reaches the search index.

The comparison is a second copy of the loaders' rules (`learning_resources/etl/shadow.py`), not the loaders themselves. It tells you whether the new pipeline's data matches what is stored. It does not prove the load runs, so the first write after a flip is still the first time the loaders see that batch.

`SyncOCWCoursesTask` loads one course at a time, so its shadow calls the comparison itself. It compares every course in the view whatever its `etl_checksum`, leaves the hash out (the legacy load stores none), and keeps the courses the view lists by url out of the prune, as the load does. It still matches a course on `readable_id`, so a course whose term or year changed reads as `created`, where the load updates the stored course with the same url.

1. In Django admin, create or edit the row for each resource type from the table above, leave `owner` as it is and set `shadow` to the new pipeline. All of a source's rows that one load writes together (e.g. `podcast` and `podcast_episode`, `video_playlist` and `video`) need it. Playlists and videos are compared only for `youtube` with `shadow` set to `warehouse`, so admin refuses a shadow on any other `video_playlist` or `video` row (e.g. `ovs`).
2. Run the new pipeline as you would for the flip, or wait for its schedule:
   - warehouse: `<SyncTask>.delay()`. A shadow run is always a full refresh and leaves the incremental watermark alone. The task logs how many items the loaders compared, since they load none. A shadow of `SyncYouTubeTask` queues no playlist loads and leaves the video channels alone.
   - webhook: materialize the source's delivery asset in Dagster. The response, in the materialization's metadata, carries each pair's `counts` under `shadow`. A batch with any shadowed pair is a shadow run as a whole, so a pair the webhook already owns is not written by that batch. A `video` pair the webhook owns is not compared in that batch: its entry has an `error` and no counts. A pair the webhook neither owns nor shadows still rejects the whole batch with `409`.
3. Read the report at `/admin/learning_resources/etlshadowrun/`. There is one per `(etl_source, resource_type)` per run, and the last 20 per pipeline are kept.

Each report has:

- `counts`: the `items` in the batch, resources `created`, `unpublished`, `republished`, `updated` and `unchanged`, and the stored totals (`before`, `before_published`);
- `details.created`, `unpublished`, `republished` and `updated`: the `readable_id`s behind each count. `unpublished` is the resources the batch leaves out or marks unpublished, `republished` the stored unpublished ones it publishes, and `updated` every resource with a field change, including ones that are also in the other two lists;
- `details.field_counts`: how many updated resources changed each field (`title`, `runs[].prices`), the quickest way to see a systematic difference;
- `details.changed`: `[stored, incoming]` per field for the first 200 updated resources;
- `error`: set when the load raised (e.g. an empty view), in which case the task fails too, as it would as the owner. The mass-unpublish guard does not stop a shadow: it logs a warning and the report lists what the owner's run would unpublish. It is also set when the load never reached one of the comparisons above for the pair, so that an uncompared pair doesn't read as a clean one.

What is compared: every key of an item that is a column of the resource, the columns a loader sets for an item that leaves them out (`delivery`, `resource_category`), `published` as the loader would set it (false for a course or program with no runs and a podcast with no episodes), `test_mode` and `require_summaries` as the loader sets them for a force-ingested course, topics with the parents the loader adds, `offered_by`, image, departments, content tags, the course, podcast or episode detail row, each run by `run_id` (its columns, prices, instructors and image, and the runs a prune would unpublish), a program's children as its load would find them by `readable_id`, a playlist's channel and its videos in order, a video's duration, and the published resources a pruning load would unpublish. A `create_videos` false (OCW) playlist's videos are compared as their matched content files and course would make them, and a playlist with too few matches is counted as unpublished.

What is not: fields the loaders derive from a course's or program's runs (`availability`, `prices`, `next_start_date`, the duration and commitment fields; `_RUN_DERIVED` in `shadow.py`), topics found by similarity for a document or video that has none, a playlist's topics (the most common of its videos'), deduplication by `unique_field`, runs that moved between courses, the courses a program load writes, video channels, content files, the search index, and anything a pipeline writes without going through those comparisons. The videos of a playlist with too few matches are counted as unpublished now, where the owner's run unpublishes them on its next run.

Things a shadow run costs while it is on:

- Every run of the task is a shadow run and a full refresh for as long as `shadow` is set.
- If one task loads several types together and the pipeline already owns some of them, setting `shadow` on the rest makes the whole run a shadow run, so the types it owns stop being written until `shadow` is cleared.
- The stored side is read while the owner may be writing, so a resource the owner changes during the run is compared in whichever state the read found it.

When the report is clean, clear `shadow` and set `owner` (below). Clear `shadow` on its own to stop shadowing.

## Flip

A saved row applies to the next run or request. `get_owner` and `run_mode` read the table every time, with no cache (`learning_resources/etl/ownership.py`), so nothing needs a restart. Read the rows back from `./manage.py shell` after saving them: `ETLSourceOwnership.objects.filter(etl_source="<source>")`.

For a webhook source:

1. In Django admin, create a row per resource type from the table above with `owner` set to `webhook`.
2. In Dagster, materialize the source's delivery asset by hand (e.g. `mit_learn_delivery/mitpe_webhook`). That's the first write, so it happens while you're watching.
3. Once it checks out (below), start the source's delivery sensor (e.g. `mitpe_delivery_sensor`).
4. The webhook refuses a batch that would unpublish more than 10% of the source's published resources of a type, the limit the warehouse tasks apply. It answers `422`, writes nothing from the batch, its other groups included, and the Dagster run fails. A `sync` pair with no resources counts as unpublishing all of it, and so does a delivered resource with `published: false`, or a delivered course or program with no runs. A `test_mode` course a batch leaves out doesn't count, because the prune skips it. If you have explained a larger difference, send `"allow_mass_unpublish": true` in the request. To send it from Dagster, materialize the delivery asset by hand with the run config below. It applies to that run only, so the sensor's next run is limited again (the data platform's `dg_projects/delivery/CONTRIBUTING.md`, "When MIT Learn refuses a batch", has the rest). A type with fewer than ten published resources is over the limit as soon as one is removed. `mitpe` programs are like that today, and `mitpe` delivers courses and programs in one batch, so a program leaving the feed stops its courses updating too until the batch is sent that way.

   ```yaml
   ops:
     # or mit_learn_delivery__mit_climate_webhook / mit_learn_delivery__oll_webhook
     mit_learn_delivery__mitpe_webhook:
       config:
         allow_mass_unpublish: true
   ```

   The op key is the asset key joined with `__`, and the Open Learning Library asset is `oll_webhook`, not `open_learning_library_webhook`.

For a warehouse source:

1. Create the rows with `owner` set to `warehouse`.
2. Run the source's `BaseWarehouseETLTask` in full from `./manage.py shell` rather than waiting for its beat entry: `<SyncTask>.delay(full_refresh=True)`. Only a full refresh prunes. (`SyncPodcastsTask`, `SyncYouTubeTask`, `SyncXproCoursesTask`, `SyncXproProgramsTask`, `SyncMITxOnlineCoursesTask`, `SyncMITxOnlineProgramsTask` and `SyncOCWCoursesTask` are the catalog sources with a warehouse task so far, the news feeds have theirs in `news_events.tasks`, and [Content files](#content-files) has its own. `profiles.tasks.SyncProgramCertificatesTask` writes certificates, not catalog resources, so ownership doesn't apply to it.) For a news or events feed, first wait for any of its `news_events.tasks.get_*` runs already in progress to finish: a legacy pipeline checks ownership only when it starts, so a run that started before the flip still loads and prunes the feed.
3. These tasks fail before writing if the run would unpublish more than 10% of the source's published resources of a type, since that is what a partly built view looks like. If the pre-flip comparison showed a larger difference and you have explained it, pass `allow_mass_unpublish=True` to `.delay()` or `.run()`. A type with fewer than ten published resources (e.g. xPRO programs) is over the limit as soon as one is removed, so its scheduled run fails, writing nothing, until it is run that way. The four feed tasks are the exception: a run may also delete up to 10 items whatever their share (`DELETE_FLOOR` in `news_events/etl/warehouse.py`), since Medium's feed replaces several of its ten posts on a busy day. A feed with ten or fewer stored items is therefore never refused, and a partial build of it deletes what the build left out.
4. For OCW, flip only once the platform's `ocw_content` load has read the whole live bucket. The view lists only the courses read so far, so a partial view would unpublish the rest. Flipping `ocw`/`course` also stops the ocw-studio webhook from loading OCW content files, since `ocw_courses_etl` loads a course and its files together, and `SyncOCWCoursesTask` loads no content files. Flip `ocw`/`content_file` first (see [Content files](#content-files)). `SyncOCWCoursesTask` loads only the courses whose row changed since the warehouse last loaded them (by `etl_checksum`, which any other load clears), so to reload every course, clear it first: `LearningResource.objects.filter(etl_source="ocw").update(etl_checksum=None)`. A reload of every course hasn't been timed yet, so time it in the QA rehearsal. A run stopped at 55 minutes keeps the courses it loaded, each with its `etl_checksum`, and prunes nothing, so the next run picks up where it stopped and a longer reload finishes over several runs.
5. `update-podcast-transcripts` stays on the legacy schedule (06:30 and 23:30 UTC), paired with `update-podcasts`. `SyncPodcastsTask` loads at 10:00 UTC, so after a podcast flip a new episode's transcript lands at 23:30 UTC, not 30 minutes after the episode.
6. The data platform can run the catalog syncs for OCW, xPRO and MITx Online, the Canvas content-file sync, and the four feed syncs (from `integrations__learn__news_feed_items` and `integrations__learn__event_feed_items`) as soon as it rebuilds their views, with a signed `POST /api/v1/webhooks/warehouse_views_rebuilt/` naming the views, e.g. `{"views": ["integrations__learn__ocw_courses"]}`. It queues a full run of each sync that reads one of them, a source's programs after its courses, and the xPRO programs after a rebuild of `integrations__learn__xpro_courses` too, since the programs sync drops a course Learn doesn't have yet. It answers `200` whoever owns the source, because the task checks ownership when it runs. A view no sync reads is skipped and named in the response. The beat entries stay as the daily reconciliation.
7. One run of a warehouse task syncs at a time. A run queued while another run of the same task holds its lock (the beat entry, a webhook, or a `.delay()` from the shell) re-queues itself every minute for up to an hour, then gives up to the task's next run. A `.run()` from the shell raises `Retry` instead, and writes nothing. A queued run is stopped at 55 minutes, wherever it is, so that it ends inside its lock.

### Content files

`content_file` cuts over separately from its source's courses, by warehouse pull only so far:

| Source       | Row to flip    | Legacy path                                                      | Warehouse task                   | Runs (UTC) |
| ------------ | -------------- | ---------------------------------------------------------------- | -------------------------------- | ---------- |
| `xpro`       | `content_file` | `update-xpro-files-every-1-day`, the content_files webhook       | `SyncXproContentFilesTask`       | 13:30      |
| `ocw`        | `content_file` | `ocw_courses_etl`                                                | `SyncOCWContentFilesTask`        | 14:00      |
| `mitxonline` | `content_file` | `update-mitxonline-files-every-1-day`, the content_files webhook | `SyncMITxOnlineContentFilesTask` | 14:30      |

The data platform's senders can trigger the same load for one run with a signed `POST /api/v1/webhooks/extracted_content_files/`. It answers `200` whoever owns the source, and the load does nothing until the warehouse does, so move a source's sender with its flip: until then, the run waits for the legacy task's next sweep, because `content_files/` no longer fires for it. The response counts the entries it skipped because the source has no pull. Only `mitxonline`, `xpro` and `ocw` have one.

The views are too large to read in one query, so a sync never does. It reads one row of aggregates per run (row count, and the count and latest value of `last_modified`, and of `release_date` for Open edX) and queues one `load_warehouse_content_files` per run whose aggregates differ from the fingerprint in `LearningResourceRun.checksum`, on the `edx_content` queue. A load reads that run's rows and calls `load_content_files`. A run reads as changed if it has no published files, whatever the fingerprint says.

- Content files can't be shadowed: admin refuses `shadow` on the row. Compare with `/api/v1/contentfiles/` by hand before the flip.
- Before flipping, confirm that a query for one run on the view prunes its data files through StarRocks. Thousands of runs load on the first sync, and every load scans the whole view if it doesn't.
- For `ocw`, flip `content_file` before `course`. `ocw_courses_etl` loads a course's files only while `course` is legacy, so `course` first leaves no pipeline loading them. With `content_file` flipped first, `ocw_courses_etl` keeps loading the course and leaves the files to the warehouse.
- The first sync after a flip loads every run, because the stored checksums are the archive ETL's. Each load upserts every file and queues the run's reindex. Qdrant embeds only files whose checksum changed, so the cost there is the files whose text differs from the platform's.
- A sync fails before queueing anything if the runs it would load have shrunk by more than 10% of the source's published files, counting each run's published files less the view's rows for it. It compares counts, not keys, so each load also checks its own run by key before it writes anything: it fails if it would unpublish more than 10% of the run's published files, or more than 10 files for a run of under 100. A failed load leaves the run to be queued again by the next sync, and fails the same way until the removal is allowed. Pass `allow_mass_unpublish=True` when the removal is real. On the sync, it lifts the sync's check, and each load it queues leaves out of its key check the files its run's count drop explains, so a run whose files were renamed is still refused. On one run's load, it lifts that run's key check: `load_warehouse_content_files.delay("<source>", "<run_id>", <row count>, allow_mass_unpublish=True)`. The `extracted_content_files` webhook never sends it.
- A load reads a run short of the count the sync saw (the view was rebuilt in between) and it still upserts, but unpublishes nothing and clears the fingerprint, so the next sync loads the run again. A file whose extraction failed keeps its stored row. A run the view doesn't list is left alone. A run with no rows keeps its files.
- A sync doesn't notice a change to the platform's model that moves none of those aggregates. To reload one run, read its row count from the view and pass it: `load_warehouse_content_files.delay("<source>", "<run_id>", <row count>)`. With no count the load trusts what it reads and prunes on it. To reload a source on its next sync: `LearningResourceRun.objects.filter(learning_resource__etl_source="<source>").update(checksum=None)`.
- The views don't carry units (`Unit`, `UnitContentFile`), so after the flip a run keeps the units the archive ETL built, less their links to files a load unpublished, and a new run has none.
- Roll back by deleting the row or setting it to `legacy`. `import_all_*_files` skips an archive it has already read, by `archive_key`, so files come back on the run's next export or with `overwrite=True`. OCW has no archive to skip: a course's files reload on its next `ocw_courses_etl` load.

Between the flip and the new owner's first run, the legacy task only skips. The source's data goes stale but nothing is unpublished.

### View counts

`LearningResource.view_count` is keyed `posthog`/`view_count`. Type it into the admin form as written. With `warehouse` as owner, `get_learning_resource_views` (beat entry `update_posthog_events`) returns before reading PostHog, and `SyncViewCountsTask` (every 3 hours, at :40) writes the counts in the data platform's `integrations__learn__resource_view_counts`, which counts PostHog's events per resource by this app's rule.

- Don't flip until the platform holds PostHog's whole history. Its live ingest starts at 2026-09-18 11:00 UTC, and the earlier events come from a backfill. Until that has loaded every hour back to 2025-01-01 and `stg__posthog__learn__s3__learning_resource_events` has been rebuilt with `--full-refresh`, the view counts fewer events than Learn stored for any resource viewed before then, and the first sync lowers those counts, which reorders the `views` sort.
- Only published resources are written, and only those whose count changed. Each one is reindexed, as the legacy recount does. A resource the view doesn't list keeps its count.
- Nothing notifies Learn when the view is rebuilt (the data platform's `LEARN_WAREHOUSE_VIEWS` doesn't list it), so the beat entry is the only trigger. The view is rebuilt every 4 hours, so a count trails PostHog by up to about 4 hours plus the time to the next sync.
- The view can't be shadowed. Before the flip, compare its `view_count` with the stored counts by hand. Expect small differences on recently viewed resources, since each side counts up to its own last load. The sync logs how many counts it lowered: a lowered count means the view holds fewer events for the resource than Learn stored.
- `LearningResourceViewEvent` stops growing after the flip. The `calculate_view_counts` command, which recounts from it, does nothing while the warehouse owns the counts. A resource whose `view_count` is null still counts its stored events for the `views` API field.
- Roll back by deleting the row or setting it to `legacy`. The next legacy run reads PostHog from the last stored event, so it loads everything since the flip and recounts the resources it touches. A resource it doesn't touch keeps the count the warehouse wrote, and nothing recounts every resource on a schedule, which matters most when the rollback is for a flip that lowered counts. After the first successful legacy run following the rollback, run `./manage.py calculate_view_counts`, then `./manage.py update_index --courses --programs --podcasts --podcast_episodes --videos --video_playlists --documents`. `calculate_view_counts` writes only the database, so search keeps the lowered `views` sort until the reindex. Recount after that legacy run, not before, or recently viewed resources briefly drop to their pre-flip counts.

## After the flip

- The new owner's run succeeded: for the webhook, a successful Dagster run and a Learn log line `learning_resources webhook processed: {...}` with each group `loaded`; for the warehouse, the task's logged row count.
- Published counts per resource type match the baseline, adjusted for the differences you explained before the flip.
- The next legacy beat run logs `Skipping legacy write for <source>` and nothing else writes the source.
- The source's resources still look right on the site and in search.

## Roll back

1. Delete the source's rows, or set them to `legacy`. Not for OVS: it has no legacy pipeline left, so this stops OVS loading (see [Cut a source over as a unit](#cut-a-source-over-as-a-unit)).
2. Stop the delivery sensor, or leave the warehouse beat entry alone (it skips from now on). A delivery sensor left running fails with `409` on every delivery.
3. Run the legacy task by hand, e.g. `get_mitpe_data.delay()`. Legacy is a full sync: it republishes every resource in its batch, including any the new owner unpublished, and unpublishes anything the new owner created that legacy doesn't know.

   OCW is the exception. Run `get_ocw_data.delay()`. Legacy OCW unpublishes nothing, so a course the warehouse unpublished stays unpublished unless its data.json is still in the bucket. Legacy skips a course whose stored `last_modified` is not older than its data.json, but it looks the course up by its primary course number, which matches the stored readable id only for a course with no term or year. `SyncOCWCoursesTask` stores the time the platform read a course as its `last_modified`, which is later than the data.json, so those few courses are skipped until they change. `force_overwrite=True` reloads them too, at the cost of extracting the text of every content file again.

4. Check the published counts against the pre-flip baseline.

Fields only the new owner writes (e.g. `podcast_episode.rss` from the platform) stay as they are until legacy overwrites them. That's harmless.

## QA rehearsal

Do the whole procedure on RC first, with the QA data platform. RC has its own ownership rows, so its flip changes nothing in production, and production needs the same edits afterwards.

- Webhook sources: QA Dagster delivers to `api.rc.learn.mit.edu`. The delivery sensors aren't registered in QA, so materialize the asset by hand for every delivery, not only the first.
- Warehouse sources: RC reads the QA data platform's views. `WAREHOUSE_CATALOG` and `WAREHOUSE_SCHEMA` default to the production catalog (`main/settings_course_etl.py`), and ol-infrastructure sets them to `ol_data_lake_qa` and `ol_warehouse_qa_integrations` for QA. Those views are built from QA's copy of each source, so a difference in an RC shadow can come from the QA build rather than the pipeline, and it then says nothing about production. RC's first xPRO shadow (2026-11-04) had production URLs and image buckets on every course and program, because the QA views carry them. Fix such a difference in the platform, or set it aside as QA-only, before reading the rest of the report.
- RC has `STARROCKS_HOST` and `STARROCKS_USER` set, so every warehouse beat entry runs there, and a row with `owner` set to `warehouse` loads that source for real, unpublishing included. List RC's rows before starting: `ETLSourceOwnership.objects.exclude(owner="legacy")`.
