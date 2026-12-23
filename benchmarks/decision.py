"""Shared bounded inspect/recall loop; simulator-independent."""
import json
import numpy as np
from common import write,append
from planner import image_content,OperationalError
from experience import valid_recall

def choose(planner,memory,snapshot,panorama,step):
 paths=[str(panorama)];messages=[{'role':'user','content':[{'type':'input_text','text':json.dumps(snapshot,default=lambda v:np.asarray(v).tolist())},image_content(panorama)]}];inspections=0;corrections=0;recalls=0
 representation=getattr(planner,'task_representation',None)
 reviewer=getattr(planner,'completion_review',None)
 representation_index=None
 if representation is not None:
  if hasattr(representation, 'canonical_update'):
   record=memory.records[snapshot['current_node_id']]
   if str(record['panorama']) != str(panorama):
    raise ValueError('Panorama does not match current capture')
   representation.observe(snapshot,memory.history,record['views'])
  else:
   representation.observe(snapshot,memory.history)
  representation_index=len(messages[0]['content'])
  messages[0]['content'].append({'type':'input_text','text':''})
 if reviewer is not None:reviewer.observe(snapshot,panorama,memory)
 training_experience=planner.training_context(snapshot,step) if getattr(planner,'mode','off')=='sparse' else None
 if training_experience is not None:
  messages[0]['content'].append({'type':'input_text','text':json.dumps({'training_experience':training_experience})})
 while True:
  task_context=representation.context() if representation is not None else None
  if reviewer is not None and reviewer.feedback is not None:task_context['completion_review_feedback']=reviewer.feedback
  if task_context is not None:messages[0]['content'][representation_index]['text']=json.dumps({'task_representation':task_context})
  context_name='context_%03d_%d_%d_%d'%(step,inspections,corrections,recalls)
  if reviewer is not None:context_name+='_review%d'%reviewer.replans
  write(memory.root/(context_name+'.json'),{'snapshot':snapshot,'image_paths':paths,'inspect_count':inspections,'recall_count':recalls,'training_experience':training_experience,'task_representation':task_context})
  decision=planner.decide(step,messages);action,target=decision['action'],decision['node_id'];legal={'move':snapshot['legal_move_ids'],'stop':snapshot['legal_stop_ids'],'inspect':snapshot['legal_inspect_ids'] if inspections<2 else []}
  messages.append({'role':'assistant','content':[{'type':'output_text','text':json.dumps(decision)}]})
  if action=='recall' and getattr(planner,'mode','off')=='on_demand' and recalls<2 and valid_recall(decision):
   recalls+=1;append(memory.root/'decisions.jsonl',{'step':step,'decision':decision})
   result=planner.experience.query(decision['memory_request'],step)
   result['remaining_recalls']=2-recalls
   messages.append({'role':'user','content':[{'type':'input_text','text':json.dumps(result)}]});continue
  if target not in legal.get(action,[]):
   if corrections>=1:raise OperationalError('Repeated illegal action target')
   corrections+=1;messages.append({'role':'user','content':[{'type':'input_text','text':'Invalid action. Choose a legal target: '+json.dumps(legal)+'; remaining memory recalls: '+str(2-recalls)}]});continue
  if reviewer is not None:
   if not reviewer.commit(decision,step,memory):
    messages.append({'role':'user','content':[{'type':'input_text','text':json.dumps({'completion_review':reviewer.feedback,'instruction':'The proposed action was NOT executed. Keep the retained task state and choose a legal action using this feedback.'})}]})
    continue
  elif representation is not None:representation.commit(decision.get('task_state'),step)
  action,target=decision['action'],decision['node_id']
  append(memory.root/'decisions.jsonl',{'step':step,'decision':decision})
  if action!='inspect':return decision
  inspections+=1;record,images=memory.inspect(target);paths.extend(images)
  if representation is not None and images:representation.inspected(target,step)
  if reviewer is not None:reviewer.inspected(target,step,record,images)
  messages.append({'role':'user','content':[{'type':'input_text','text':json.dumps({'inspected_node':record,'remaining_inspections':2-inspections},default=lambda v:np.asarray(v).tolist())}]+[image_content(p) for p in images]})

