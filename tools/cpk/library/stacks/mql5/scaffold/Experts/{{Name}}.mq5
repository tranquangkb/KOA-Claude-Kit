//+------------------------------------------------------------------+
//| {{Name}}.mq5: starter Expert Advisor created by KOA Kit.
//| The first task in tasks/ replaces the placeholder logic.
//+------------------------------------------------------------------+
#property strict
#property version "0.10"

#include <{{Name}}/Signals.mqh>

input double InpRiskPercent = 1.0;  // risk per trade, % of balance (change only by decision)

int OnInit()
  {
   if(InpRiskPercent <= 0.0 || InpRiskPercent > 5.0)
      return INIT_PARAMETERS_INCORRECT;
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
  }

void OnTick()
  {
   if(SignalNone())
      return;
  }
