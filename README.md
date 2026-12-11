# Local HTTP Speedtest Lab

Created and owned by Shoukhin.

Run bounded HTTP download and upload measurements on a loopback-only server with a parallel-stream Python client.

## Usage

Python 3.10+; standard library only.

Run the server and client in separate terminals on the same machine. Stop the server with Ctrl+C. The HTTP server binds exclusively to loopback; do not reverse-proxy it or expose it publicly. Download bytes are zero-filled and no upload body is persisted. Parallel throughput is aggregate payload bytes divided by elapsed wall-clock time, including setup and completion. The service rejects oversized requests and caps concurrent handlers; it is not a hardened public service.

```sh
python tool.py serve --port 8765
# In a second terminal:
python tool.py measure --port 8765 --mode download --bytes 1048576 --streams 4
python -m unittest -v
```

## AI and automation integration

| Field | Details |
| --- | --- |
| Interface | CLI |
| Runtime | Python 3.10+ |
| Input | Loopback server port, upload or download mode, bytes per stream and number of streams. |
| Output | Validated bytes transferred, elapsed wall-clock time and aggregate application-payload throughput. |
| Limitations | Loopback-only laboratory, not an Internet or multi-WAN benchmark. No public listener, browser UI, TLS or authentication. Measurements include HTTP and local processing overhead. Limit 8 streams per test and 8 MiB per request. |

Use synthetic or authorized inputs. Read actual source and examples before integrating. No execution permission or external search ranking is implied.

Machine-readable discovery: [project-metadata.json](project-metadata.json), [llms.txt](llms.txt).

## Search topics

#Speedtest #Http #NetworkPerformance #Bandwidth #Benchmark #Python #UnlimitedbdLabs #OpenSource #Automation #OfflineTools

## License
MIT. See LICENSE.
