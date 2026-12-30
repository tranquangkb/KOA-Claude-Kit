## Module structure
- The main EA `Experts/<EA>.mq5` stays thin: `OnInit`, `OnTick`, `OnDeinit` only coordinate.
- Logic lives in `Include/<Project>/` by module, one class per `.mqh` file with an include guard (`#ifndef`/`#define`):
  `Signals/` (signals), `Filters/` (session, news, spread filters), `Risk/` (volume, loss limits), `Execution/`
  (orders), `Utils/`.
- Dependency direction: Signals and Filters never place orders; only `Execution/` calls `CTrade`; Risk decides the
  volume before Execution runs.

## Naming
- Inputs prefixed `Inp` (`InpRiskPercent`), members `m_`, globals `g_`, classes prefixed `C`, constants and enums `UPPER_CASE`.
- Inputs grouped with `input group` and commented so the tester shows the description.

## Errors and logging
- Check the result of every trade call (`ResultRetcode()` of `CTrade`); `ResetLastError()` before and `GetLastError()`
  after important API calls.
- Indicator handles are checked for `INVALID_HANDLE` in `OnInit` and released with `IndicatorRelease` in `OnDeinit`.
- `PrintFormat` with a module prefix; never print on every tick.

## Performance
- Compute signals only on a new bar; `CopyBuffer` only the bars needed; never walk the whole history in `OnTick`.

## Tests
- Strategy Tester with a fixed `.ini` (symbol, timeframe, period, tick model, deposit); reports saved in `evidence/`.
- Compare results with the baseline recorded in `DECISIONS.md`; never change the test period to improve the numbers.

## Limits
- Compile with 0 errors and 0 warnings (GT-CLEAN reads the MetaEditor log; check the result line format on your machine).
- Functions ≤ 60 lines, files ≤ 600 lines.

## Avoid
- Magic numbers in orders (use inputs or constants); `Sleep` in `OnTick`; mutable globals outside classes.

## Sources
- https://www.mql5.com/en/docs
- https://www.mql5.com/en/docs/standardlibrary/tradeclasses/ctrade
- https://www.mql5.com/en/docs/basis/oop
- https://www.metatrader5.com/en/terminal/help/algotrading/testing
- https://www.metatrader5.com/en/metaeditor/help/beginning/integration_ide
