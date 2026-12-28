package httpx

import (
	"math"
	"net"
	"net/http"
	"strconv"
	"strings"
	"sync"
	"time"

	"golang.org/x/time/rate"
)

// RateLimit lets each client make perMinute requests a minute (a token bucket: perMinute at once, then one every
// 1/perMinute of a minute), on every path but the exempt ones (the probes). It wraps the whole router, so it counts
// each request before routing: every route is covered however it was added, and unknown paths count too. Over the
// limit, it sets Retry-After and calls fail (a 429 problem).
//
// The client is the connection's address; with trustProxy, the last address in X-Forwarded-For, which the load
// balancer in front of the app appends (the earlier ones come from the client and can be anything).
//
// Counts live in this process: with several instances each one counts on its own, so a client gets the limit once
// per instance. A shared limit needs a shared store (Redis), in front of the app or here.
func RateLimit(perMinute int, trustProxy bool, exempt []string, fail func(http.ResponseWriter, *http.Request), next http.Handler) http.Handler {
	skip := make(map[string]bool, len(exempt))
	for _, path := range exempt {
		skip[path] = true
	}
	limiter := newClientLimiter(perMinute)
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if skip[r.URL.Path] {
			next.ServeHTTP(w, r)
			return
		}
		if wait := limiter.take(clientOf(r, trustProxy), time.Now()); wait > 0 {
			w.Header().Set("Retry-After", strconv.Itoa(int(math.Ceil(wait.Seconds()))))
			fail(w, r)
			return
		}
		next.ServeHTTP(w, r)
	})
}

// clientOf is the address that identifies the client of r.
func clientOf(r *http.Request, trustProxy bool) string {
	if trustProxy {
		forwarded := r.Header.Values("X-Forwarded-For")
		if len(forwarded) > 0 {
			hops := strings.Split(forwarded[len(forwarded)-1], ",")
			if last := strings.TrimSpace(hops[len(hops)-1]); last != "" {
				return last
			}
		}
	}
	host, _, err := net.SplitHostPort(r.RemoteAddr)
	if err != nil {
		return r.RemoteAddr
	}
	return host
}

// clientLimiter keeps one token bucket per client. A bucket left alone for a minute is full again, the same as a
// new one, so the buckets of clients idle that long are dropped (checked at most once a minute).
type clientLimiter struct {
	mu        sync.Mutex
	every     rate.Limit
	burst     int
	clients   map[string]*bucket
	lastSweep time.Time
}

type bucket struct {
	limiter *rate.Limiter
	seen    time.Time
}

func newClientLimiter(perMinute int) *clientLimiter {
	return &clientLimiter{
		every:   rate.Every(time.Minute / time.Duration(perMinute)),
		burst:   perMinute,
		clients: map[string]*bucket{},
	}
}

// take spends one of client's requests at now. It returns 0 when the request may go, else how long to wait.
func (c *clientLimiter) take(client string, now time.Time) time.Duration {
	c.mu.Lock()
	defer c.mu.Unlock()
	if now.Sub(c.lastSweep) >= time.Minute {
		for key, b := range c.clients {
			if now.Sub(b.seen) >= time.Minute {
				delete(c.clients, key)
			}
		}
		c.lastSweep = now
	}
	b, ok := c.clients[client]
	if !ok {
		b = &bucket{limiter: rate.NewLimiter(c.every, c.burst)}
		c.clients[client] = b
	}
	b.seen = now
	reservation := b.limiter.ReserveN(now, 1)
	if wait := reservation.DelayFrom(now); wait > 0 {
		reservation.CancelAt(now)
		return wait
	}
	return 0
}
