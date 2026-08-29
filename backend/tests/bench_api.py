import time, urllib.request, json

def bench_endpoint(name, url):
    times = []
    for _ in range(5):
        t0 = time.perf_counter()
        with urllib.request.urlopen(url) as r:
            data = r.read()
            status = r.status
        t1 = time.perf_counter()
        times.append((t1 - t0) * 1000)
    avg = sum(times) / len(times)
    min_t = min(times)
    max_t = max(times)
    print(f"{name:30}: Avg {avg:6.2f}ms | Min {min_t:6.2f}ms | Max {max_t:6.2f}ms | Bytes: {len(data)}")

bench_endpoint("GET /health", "http://127.0.0.1:8000/health")
bench_endpoint("GET /api/v1/products (all)", "http://127.0.0.1:8000/api/v1/products?currency=USD")
bench_endpoint("GET /api/v1/products/1", "http://127.0.0.1:8000/api/v1/products/1?currency=USD")
bench_endpoint("GET /api/v1/products/2", "http://127.0.0.1:8000/api/v1/products/2?currency=USD")
bench_endpoint("GET /api/v1/products/4", "http://127.0.0.1:8000/api/v1/products/4?currency=USD")
bench_endpoint("GET /api/v1/deals", "http://127.0.0.1:8000/api/v1/deals?currency=USD")
bench_endpoint("GET /api/v1/stores", "http://127.0.0.1:8000/api/v1/stores")
bench_endpoint("GET /api/v1/currencies/rates", "http://127.0.0.1:8000/api/v1/currencies/rates")
