# 本体与证据规则

## 核心类

本体包含目标要求的 35 个类：Department、Duty、BusinessMatter、Workflow、ProcessNode、ActorRole、InformationSystem、DataResource、DataTable、DataField、BusinessConcept、MasterDataAnchor、EvidenceSource、Project、ConstructionProject、MaintenanceProject、Plan、Fund、Asset、Route、RoadSection、Bridge、Tunnel、Organization、AdministrativeDivision、BusinessQuestion、Scenario、DataNeed、EvidenceChain、CandidateRelation、DataService、InputParameter、OutputAttribute、Constraint、BusinessConfirmation。

## 核心关系

实现的关系包括：

- `departmentResponsibleForMatter`
- `matterHasWorkflow`
- `workflowHasNode`
- `nodePerformedByRole`
- `nodeProducesData`
- `matterSupportedBySystem`
- `systemContainsResource`
- `resourceImplementedByTable`
- `tableContainsField`
- `fieldMapsToConcept`
- `resourceDescribesObject`
- `candidateJoinBy`
- `questionMatchesMatter`
- `questionRequiresObject`
- `scenarioRequiresResource`
- `serviceHasInput`
- `serviceHasOutput`
- `claimSupportedByEvidence`

每个候选关系保存 source、target、predicate、置信等级、依据、证据 ID 和人工确认状态。

## “两清一图”状态规则

只有状态严格等于“有”的事项可以建立 `matterHasWorkflow` 权威关系。“无”“缺失”“待确认”仍保留为事项事实，但不生成数字化流程，也不解释为治理缺口。SHACL 的 `AuthoritativeWorkflowShape` 会验证该约束。

## SHACL

- DataResource 必须有标签、表名和证据 ID。
- DataField 必须有标签和证据 ID。
- CandidateRelation 必须有源、目标、A/B/C 等级、依据、证据和人工状态。
- 拥有权威流程的事项必须满足 `digitalStatus = 有`。

当前 `data/graph/shacl-report.txt` 结果为 `Conforms: True`。

## SPARQL 示例

```sparql
PREFIX hwy: <https://example.org/highway#>
SELECT ?resource WHERE {
  ?resource a hwy:DataResource ;
            hwy:tableName "GLCSGL.XM_ZJBF" .
}
```

```sparql
PREFIX hwy: <https://example.org/highway#>
SELECT ?matter ?status WHERE {
  ?matter hwy:matterHasWorkflow ?workflow ;
          hwy:digitalStatus ?status .
  FILTER(?status != "有")
}
```

第二个查询必须返回空集。
