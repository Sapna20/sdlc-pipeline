# Requirement: Task Tracker API

Our team needs a small REST API to track tasks.

- A user can create a task with a title and an optional description. New tasks start as "OPEN".
- The title is required and can be at most 100 characters. Invalid input should get a clear error that says which field is wrong.
- A user can list all tasks, and filter the list by status.
- A user can get one task by its id. Asking for a task that doesn't exist should return a clear "not found" error.
- A user can change a task's status to "IN_PROGRESS" or "DONE".
- A user can delete a task.

No login is needed for now. Data can be kept in memory or an embedded database; it doesn't need to survive a restart.
