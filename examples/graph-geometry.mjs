import { imagePointToData } from '../components/graph-interaction/geometry.mjs';
console.log(imagePointToData({x:50,y:50},[0,0,100,100],{min:0,max:100,scale:'linear'},{min:1,max:1000,scale:'log'}));
