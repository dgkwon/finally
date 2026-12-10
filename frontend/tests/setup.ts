import "@testing-library/jest-dom/vitest";
import { afterEach } from "vitest";
import { cleanup, configure } from "@testing-library/react";

// findBy*/waitFor default to 1 s, which a loaded machine can exceed.
configure({ asyncUtilTimeout: 5000 });

afterEach(() => cleanup());
