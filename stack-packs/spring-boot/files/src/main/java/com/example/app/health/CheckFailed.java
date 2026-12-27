package com.example.app.health;

import java.io.Serial;

/** A readiness check failed for a reason that is safe to show in the response, such as "2 pending". */
public class CheckFailed extends RuntimeException {

    @Serial
    private static final long serialVersionUID = 1L;

    public CheckFailed(String reason) {
        super(reason);
    }
}
