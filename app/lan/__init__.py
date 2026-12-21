"""LAN sharing and online-update extension points.

This package is intentionally additive: the desktop worker/UI do not import it
yet. It reserves the seams for the final multi-machine deployment:

* :class:`~app.lan.word_repo.LocalWordRepository` reads the shared Xiyou KV
  word bank from the host SQLite database.
* :class:`~app.lan.word_repo.HttpWordRepository` is the future LAN client that
  reads the same contract over HTTP.
* :func:`app.lan.server.create_server` exposes read-only JSON endpoints.
* :class:`app.lan.updater.GiteeUpdateProvider` / ``check_for_updates`` reserve
  the Gitee-based software update flow. Download/apply is not wired yet.
"""
