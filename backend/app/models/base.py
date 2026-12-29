def mysql_table_args(*constraints):
    """Build standard InnoDB utf8mb4_unicode_ci __table_args__ tuple for SQLAlchemy models."""
    opts = {
        "mysql_engine": "InnoDB",
        "mysql_charset": "utf8mb4",
        "mysql_collate": "utf8mb4_unicode_ci",
    }
    if not constraints:
        return opts
    return (*constraints, opts)
