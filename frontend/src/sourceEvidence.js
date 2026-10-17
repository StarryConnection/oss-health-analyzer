const RESOURCE_TIME_FIELDS = Object.freeze({
  commits: "commit.author.date|authored_date|commit.committer.date|committed_date",
  issues: null,
  pull_requests: null,
  contributors: null,
  releases: "published_at|released_at|created_at"
});

export function isValidResourceTimeField(resource, value) {
  return typeof value === "string" && Object.hasOwn(RESOURCE_TIME_FIELDS, resource) &&
    (/^[a-z][a-z0-9_.]{0,79}$/.test(value) || RESOURCE_TIME_FIELDS[resource] === value);
}
