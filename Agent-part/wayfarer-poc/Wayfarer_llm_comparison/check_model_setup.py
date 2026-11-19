"""One synthetic function-call request; no claims or source documents are sent."""

import argparse
import asyncio
import json
from pathlib import Path

from wayfarer_llm.config import SetupError, load_settings
from wayfarer_llm.model import Meter, ModelGateway, StopRun
from wayfarer_llm.tools import tool


async def check(settings):
    gateway = ModelGateway(settings)
    meter = Meter(settings)
    definition = tool("confirm_connection", "Return the supplied test number unchanged.",
                      {"type": "object", "properties": {"test_number": {"type": "integer"}},
                       "required": ["test_number"], "additionalProperties": False})
    try:
        response = await gateway.request(
            [{"role": "user", "content": "Connection check. Call confirm_connection with test_number 17."}],
            [definition], meter, {"type": "function", "function": {"name": "confirm_connection"}})
        calls = response["tool_calls"]
        if response["truncated"] or len(calls) != 1 or calls[0]["function"]["name"] != "confirm_connection":
            raise SetupError("The deployment did not return the required function call.")
        arguments = json.loads(calls[0]["function"]["arguments"])
        if arguments != {"test_number": 17} or type(arguments["test_number"]) is not int:
            raise SetupError("The deployment returned unexpected test arguments.")
        return {"synthetic_connection_check": "passed", "model": settings.model,
                "settings": settings.public(), **meter.summary()}
    finally:
        await gateway.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path)
    args = parser.parse_args()
    try:
        result = asyncio.run(check(load_settings(args.env_file)))
    except SetupError as error:
        parser.exit(1, "Setup: " + str(error) + "\n")
    except StopRun as error:
        parser.exit(1, "Connection check failed: " + error.reason + ". Check the course endpoint, deployment, settings and access.\n")
    except Exception:
        parser.exit(1, "Connection check failed. Confirm dependencies and the three course deployment settings.\n")
    output = Path("outputs/model_setup_check.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("Synthetic model connection and function-call check passed.")
    print("Model:", result["model"])
    print("No claims were sent. Saved outputs/model_setup_check.json.")


if __name__ == "__main__":
    main()
