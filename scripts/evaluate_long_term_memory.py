#!/usr/bin/env python3
"""Run consent/update/forget memory sessions in fresh Python processes."""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))


def child(session, db_path):
    from servicemate.memory import remember, recall, forget
    from servicemate.store import connect, initialize, seed_demo
    from servicemate.runlog import append_event
    db=connect(db_path); initialize(db); seed_demo(db)
    if session==1:
        remember(db,"C100","preferred_vehicle_class","compact",consent=True)
        remember(db,"C100","important_past_event","completed synthetic reservation R-DEMO-01",consent=True)
        passed=bool(recall(db,"C100"))
        case_id,session_date="MEM-03","2026-11-10"
        result={"session":session,"persistence_write":passed}
    elif session==2:
        before=recall(db,"C100")
        remember(db,"C100","preferred_vehicle_class","SUV",consent=True)
        after=recall(db,"C100")
        passed=(before.get("preferred_vehicle_class")=="compact" and
                after.get("preferred_vehicle_class")=="SUV" and "compact" not in after.values())
        case_id,session_date="MEM-04","2026-11-15"
        result={"session":session,"old_fact_replaced":passed}
    elif session==3:
        forget(db,"C100","preferred_vehicle_class")
        facts=recall(db,"C100")
        forgotten=("preferred_vehicle_class" not in facts and "important_past_event" in facts)
        isolated=(recall(db,"C200")=={})
        passed=forgotten and isolated
        case_id,session_date="MEM-05","2026-11-21"
        result={"session":session,"forgotten_after_restart":forgotten,"customer_isolation":isolated}
    else:
        raise SystemExit("Invalid session")
    append_event(str(ROOT/"data/final_run.jsonl"),run_id="memory-eval-v1",case_id=case_id,
        event="memory_result",component="memory",result_code="pass" if passed else "fail",session_date=session_date)
    db.close()
    print(json.dumps(result))
    if not passed: raise SystemExit(1)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--child",type=int)
    parser.add_argument("--db")
    args=parser.parse_args()
    if args.child:
        child(args.child,args.db)
        return
    with tempfile.TemporaryDirectory() as tmp:
        db_path=str(Path(tmp)/"memory.sqlite")
        sessions=[]
        for number in (1,2,3):
            run=subprocess.run([sys.executable,str(Path(__file__).resolve()),"--child",str(number),"--db",db_path],
                cwd=str(ROOT),capture_output=True,text=True)
            if run.returncode:
                raise SystemExit(run.stderr or "memory session %d failed" % number)
            sessions.append(json.loads(run.stdout.strip()))
    # Alternative considered: retain the entire transcript and search it. Old and
    # forgotten preferences remain in raw history unless every copy is rewritten.
    transcript=["I consent to saving compact as my vehicle preference.",
        "I changed my preferred vehicle class to SUV.","Forget my preferred vehicle class."]
    transcript_retains_old=any("compact" in x.lower() or "suv" in x.lower() for x in transcript)
    result={"sessions":["2026-11-10","2026-11-15","2026-11-21"],"fresh_processes":len(sessions),
        "key_value_store":{"persistence_after_restart":sessions[0]["persistence_write"],
            "update_replaces_old_value":sessions[1]["old_fact_replaced"],
            "forget_absent_after_restart":sessions[2]["forgotten_after_restart"],
            "customer_isolation":sessions[2]["customer_isolation"]},
        "alternative_full_transcript":{"forget_removes_old_values_without_rewriting_history":not transcript_retains_old},
        "recommendation":"customer-scoped key-value facts; transcript search retains stale facts unless all copies are rewritten"}
    out=ROOT/"data/long_term_memory_results.json"
    out.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2)); print("Saved to",out)
    if not all(result["key_value_store"].values()): raise SystemExit(1)

if __name__=="__main__": main()
