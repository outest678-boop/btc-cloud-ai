
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                "https://api.kraken.com/0/public/OHLC",
                params={
                    "pair": "XBTUSD",
                    "interval": {
                        "5m": 5,
                        "15m": 15,
                        "1h": 60,
                        "4h": 240
                    }[interval]
                }
            )
            response.raise_for_status()
            data = response.json()

        if data.get("error"):
            raise Exception(str(data["error"]))

        result = data["result"]
        pair_key = next(k for k in result if k != "last")
        candles = result[pair_key]

        if not candles:
            raise Exception("No market data received")
