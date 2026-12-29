-- Run only in an approved, separate Recovery database; not the Loans database.
-- Alternatively expose an approved read-only view named dbo.borrowers with these columns.
CREATE TABLE dbo.borrowers (
    id nvarchar(64) NOT NULL PRIMARY KEY,
    name nvarchar(450) NOT NULL,
    account nvarchar(64) NOT NULL DEFAULT '',
    home_phone nvarchar(255) NULL,
    mobile_phone nvarchar(255) NULL,
    email nvarchar(1000) NULL,
    other_email nvarchar(1000) NULL,
    address nvarchar(max) NULL,
    employer nvarchar(max) NULL,
    office nvarchar(max) NULL,
    search_name nvarchar(450) NOT NULL,
    account_key nvarchar(64) NOT NULL
);
CREATE INDEX ix_borrowers_name ON dbo.borrowers(search_name, id);
CREATE INDEX ix_borrowers_account ON dbo.borrowers(account_key);
