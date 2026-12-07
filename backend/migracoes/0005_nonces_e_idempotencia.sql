CREATE TABLE IF NOT EXISTS hmac_nonces (
    nonce text PRIMARY KEY,
    recebido_em timestamptz NOT NULL,
    expira_em timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_hmac_nonces_expira
    ON hmac_nonces (expira_em);
