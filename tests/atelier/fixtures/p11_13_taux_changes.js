/* Données exclusivement synthétiques ; disposition issue des captures Taux → Changes. */
(function (W) {
  W.p1113Table = function () {
    var DM=W.DeckMaker, e=DM.workspace.tableStructure.create(25,5).element;
    e.elementId='taux-changes';e.name='Taux vers Changes — synthétique';e.bindings=[];
    e.layout={x:.06,y:.04,width:.66,height:.72,rotation:0};
    e.style.showHeader=false;e.style.fontSizePt=11;e.style.fontFamily='Arial';e.style.border=null;
    e.style.cellPaddingPt={top:2,right:3,bottom:2,left:3};
    e.style.rowStyles={};e.style.cellStyles={};
    e.content.columns.forEach(function(c,i){e.style.columnStyles[c.columnKey].widthRatio=[.2,.2,.2,.2,.2][i];e.style.columnStyles[c.columnKey].format={kind:'text',decimals:0,currency:null};});
    e.content.rows.forEach(function(r,i){
      r.cells={};e.style.cellStyles[r.rowKey]={};
      e.content.columns.forEach(function(c,j){r.cells[c.columnKey]={value:'',bindingId:null};
        e.style.cellStyles[r.rowKey][c.columnKey]={fontSizePt:11,color:'#17365D',background:i%2?'#FFFFFF':'#E7E7E7'};});
    });
    ['Niveau','Last Week','Perf Ytd'].forEach(function(v,i){e.content.rows[0].cells['c'+(i+3)].value=v;
      Object.assign(e.style.cellStyles.r1['c'+(i+3)],{bold:true,color:'#FFFFFF',background:'#203864'});});
    var groups=[['Obligations',1,['US IG','US HY','EU IG','EU HY']],['Taux',6,['US 10 Y','Bund 10Y','French 10Y','Japon 10 Y','UK 10Y']],
      ['Changes',12,['EUR/USD','EUR/CNY','EUR/CHF','EUR/JPY','EUR/GBP']],['Matières\npremières',18,['Or','VanEck Gold','Miners','Bitcoin','Pétrole','Argent','Agriculture']]];
    e.content.merges=[];
    groups.forEach(function(g){
      var first=e.content.rows[g[1]];first.cells.c1.value=g[0];
      Object.assign(e.style.cellStyles[first.rowKey].c1,{bold:true,color:'#FFFFFF',background:'#203864'});
      e.content.merges.push({rowKey:first.rowKey,columnKey:'c1',rowSpan:g[2].length,colSpan:1});
      g[2].forEach(function(label,i){var r=e.content.rows[g[1]+i];r.cells.c2.value=label;
        if(g[0]==='Taux'||g[0]==='Obligations')for(var c=3;c<=5;c++){r.cells['c'+c].value='X';if(c===5)e.style.cellStyles[r.rowKey]['c'+c].color='#70AD47';}
      });
    });
    return e;
  };
})(window);
